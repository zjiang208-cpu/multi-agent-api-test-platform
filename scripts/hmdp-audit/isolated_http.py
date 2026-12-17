"""Windows local HMDP HTTP acceptance. Only ephemeral loopback services and synthetic data."""
import argparse
import json
import os
import re
import secrets
import socket
import subprocess as sp
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
import pymysql

HOST = '127.0.0.1'
FLAGS = getattr(sp, 'CREATE_NO_WINDOW', 0)


def check(ok, label):
    if not ok:
        raise AssertionError(label)


def ports():
    sockets = [socket.socket() for _ in range(4)]
    try:
        for s in sockets:
            s.bind((HOST, 0))
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


def wait_for(proc, port, log):
    for _ in range(240):
        if proc.poll() is not None:
            break
        try:
            with socket.create_connection((HOST, port), timeout=.3):
                return
        except OSError:
            time.sleep(.25)
    raise RuntimeError(f'{log} failed to start')


def build(project, work, fault=None):
    # Never run the Java project's own tests. Get the classpath, not its saved properties.
    report = project / 'target/surefire-reports/TEST-com.hmdp.HmDianPingApplicationTests.xml'
    jars = ET.parse(report).find(".//property[@name='java.class.path']").attrib['value']
    jars = [j for j in jars.split(';') if j.endswith('.jar') and Path(j).is_file()]
    check(any('spring-boot-' in j for j in jars), 'Missing local HMDP jars')
    classes = work / 'classes'
    classes.mkdir()
    resources = project / 'src/main/resources'
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ('DB_', 'SPRING_', 'REDIS_', 'RABBITMQ_', 'SERVER_', 'HMDP_', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS'))}
    env['CLASSPATH'] = ';'.join([str(classes), str(resources), *jars])
    files = sorted((project / 'src/main/java').rglob('*.java'))
    argfile = work / 'sources.txt'
    if fault:
        from fault_probe import mutated_source
        files = mutated_source(files, work, fault)
    argfile.write_text('\n'.join('"' + f.as_posix() + '"' for f in files), encoding='utf-8')
    sp.run(['javac', '--release', '8', '-parameters', '-encoding', 'UTF-8', '-d', classes, '@'+str(argfile)],
           check=True, cwd=project, env=env, creationflags=FLAGS)
    return env


def schema(q, project):
    folder = project / 'src/main/resources/db'
    raw = (folder / 'hmdp.sql').read_text(encoding='utf-8')
    ddl = re.findall(r'^CREATE TABLE \x60tb_\w+\x60\s*\(.*?^\) ENGINE[^\n;]+;', raw, re.M | re.S)
    check(len(ddl) == 11 and all('INSERT INTO' not in s for s in ddl), 'Unexpected schema')
    for statement in ddl:
        # The legacy dump uses zero timestamps rejected by MySQL 8 strict mode.
        q.execute(statement.replace(" DEFAULT '0000-00-00 00:00:00'", ""))
    migration = (folder / 'hmdp_quality_migration.sql').read_text(encoding='utf-8')
    for statement in re.sub(r'(?m)^--.*$', '', migration).split(';'):
        if statement.strip():
            q.execute(statement)
    q.execute("SELECT @@foreign_key_checks")
    check(q.fetchone() == (1,), 'FK checks disabled')


def seed(q):
    q.execute("INSERT INTO tb_user(id,phone,nick_name,icon) VALUES (1,'10000000001','Alpha','a.png'),(2,'10000000002','Beta','b.png')")
    q.execute("INSERT INTO tb_shop_type(id,name,sort) VALUES (1,'Food',2),(2,'Books',1),(3,'Music',1)")
    for i in range(1, 8):
        q.execute("INSERT INTO tb_shop(id,name,type_id,images,address,x,y,area,avg_price,open_hours) "
                  "VALUES(%s,%s,%s,'shop.png','Demo',10,20,%s,%s,%s)",
                  (i, f'Shop{i}', 1 if i < 7 else 2, 'East' if i != 2 else None,
                   50 if i != 2 else None, '9-5' if i != 2 else None))
    for i in range(1, 13):
        q.execute("INSERT INTO tb_blog(id,shop_id,user_id,title,images,content,liked) "
                  "VALUES(%s,1,1,%s,'blog.png','fixture',%s)", (i, f'Post{i}', 1 if i < 5 else 2))
    q.execute("INSERT INTO tb_voucher(id,shop_id,title,pay_value,actual_value,type,status) "
              "VALUES(1,1,'Standard',500,800,0,2),(2,1,'Flash',500,800,1,1)")
    q.execute("INSERT INTO tb_seckill_voucher(voucher_id,stock,begin_time,end_time) "
              "VALUES(2,4,'2020-01-01','2020-01-03')")


def snapshot(q):
    q.execute('SHOW TABLES')
    rows = {}
    for (table,) in q.fetchall():
        check(re.fullmatch(r'tb_\w+', table), 'Unrecognized table')
        q.execute(f'SELECT * FROM \x60{table}\x60 ORDER BY 1')
        rows[table] = q.fetchall()
    return rows


def exercise(q, redis, client):
    token = secrets.token_hex(20)
    session = 'login:token:' + token
    check(redis('DBSIZE') == '0', 'Redis not empty on entry')
    redis('HSET', session, 'id', '1', 'nickName', 'Alpha', 'icon', 'a.png')
    redis('EXPIRE', session, '90')
    redis('ZADD', 'blog:liked:1', '1', '1')
    cases = []

    def call(path, method='GET', auth=False, status=200, error=None, **kw):
        headers = {'authorization': token} if auth else {}
        if 'content' in kw:
            headers['Content-Type'] = 'application/json'
        res = client.request(method, path, headers=headers, **kw)
        label = f'{method} {path} {res.status_code}'
        check(res.status_code == status, label)
        cases.append(label)
        if status == 401:
            return
        body = res.json()
        check(body['success'] is (error is None), label + ' success')
        if error:
            check(body['errorMsg'] == error, label + ' errorMsg: ' + str(body.get('errorMsg')))
        return body.get('data')

    def ids(items):
        return [x['id'] for x in items]

    for i in (1, 2):
        key = f'cache:shop:{i}'
        check(redis('EXISTS', key) == '0', 'cold shop')
        data = call(f'/shop/{i}')
        check(data['id'] == i and data['name'] == f'Shop{i}', 'shop identity')
        check(all((k in data) == (i == 1) for k in ('area','avgPrice','openHours')), 'shop nullable fields')
        check(1700 < int(redis('TTL', key)) <= 1800, 'shop cache TTL')
        check(call(f'/shop/{i}') == data, 'warm shop response')
    call('/shop/999', error='shop not found')
    check(0 < int(redis('TTL','cache:shop:999')) <= 120, 'negative cache TTL')
    call('/shop/999', error='shop not found')
    call('/shop/0', error='shop id is invalid')
    first = call('/shop/of/type?typeId=1')
    second = call('/shop/of/type?typeId=1&current=2')
    check(ids(first) == [1,2,3,4,5] and ids(second) == [6] and
          all(s['typeId'] == 1 for s in first+second), 'shop pagination')
    check(call('/shop/of/type?typeId=1&current=3') == [], 'empty page')
    check(call('/shop/of/type?typeId=999') == [], 'missing type')
    call('/shop/of/type?typeId=1&current=0', error='current must be greater than 0')
    normal = call('/voucher/1')
    flash = call('/voucher/2')
    check(normal['status'] == 2 and not {'stock','beginTime','endTime'}.intersection(normal), 'ordinary voucher')
    check(flash['stock'] == 4 and flash['beginTime'] and flash['endTime'], 'expired flash voucher')
    call('/voucher/999', error='voucher not found')
    call('/user/me', status=401)
    check(call('/user/me', auth=True) == {'id':1,'nickName':'Alpha','icon':'a.png'}, 'session summary')
    check(int(redis('TTL',session)) > 90, 'session refresh')
    hot = call('/blog/hot')
    page2 = call('/blog/hot?current=2')
    check(len(hot)==10 and ids(hot+page2)==list(range(12,0,-1)), 'blog tie order')
    check(all(x['isLike'] is False for x in hot+page2), 'anonymous likes')
    check(call('/blog/1')['isLike'] is False, 'anonymous blog')
    liked = call('/blog/1', auth=True)
    check(liked['isLike'] is True and liked['name']=='Alpha', 'liked blog and author')
    check(call('/blog/2', auth=True)['isLike'] is False, 'not liked')
    check(call('/blog/hot?current=2',auth=True)[-1]['isLike'] is True, 'liked on page two')
    cache = 'cache:shopType'
    types = call('/shop-type/list')
    check([t['sort'] for t in types]==[1,1,2] and redis('TTL',cache)=='-1','type sort and TTL')
    check(call('/shop-type/list') == types,'warm types')
    call('/shop-type','POST',status=401,json={'name':'Denied'})
    created = call('/shop-type','POST',True,json={'name':'  Trial  '})
    tid = created['id']
    check(created['sort']==0 and created['name']=='Trial' and redis('EXISTS',cache)=='0','create invalidation')
    check(tid in ids(call('/shop-type/list')), 'new type visible')
    call('/shop-type','POST',True,json={'name':'Trial'},error='shop type name already exists')
    call('/shop-type/1','DELETE',True,error='shop type has shops and cannot be deleted')
    call(f'/shop-type/{tid}','DELETE',True)
    check(redis('EXISTS',cache)=='0','delete invalidation')
    check(set(ids(call('/shop-type/list')))=={1,2,3},'type list restored')
    call(f'/shop-type/{tid}','DELETE',True,error='shop type not found')
    for payload in (b'null',b'',b'{'):
        call('/user/info','PUT',True,status=400,error='Request body is invalid',content=payload)
    q.execute('SELECT COUNT(*) FROM tb_user_info')
    check(q.fetchone()==(0,),'invalid writes')
    call('/user/info','PUT',True,json={'userId':2,'fans':88,'followee':89,'city':'A','introduce':'hello'})
    call('/user/info','PUT',True,json={'city':'B'})
    q.execute('SELECT user_id,city,introduce,fans,followee FROM tb_user_info')
    check(q.fetchall()==((1,'B','hello',0,0),),'profile ownership and partial update')
    q.execute('DELETE FROM tb_user_info WHERE user_id=1')
    redis('DEL',session,'blog:liked:1',cache,'cache:shop:1','cache:shop:2','cache:shop:999')
    check(redis('DBSIZE')=='0','Redis leftovers')
    return cases


def run(args, work):
    project = args.project.resolve()
    env = build(project, work, args.fault)
    dbport, rport, httpport, mqport = ports()
    data = work / 'data'
    mysql = [str(args.mysqld), '--no-defaults', '--console', '--datadir='+str(data),
             '--basedir='+str(args.mysqld.parent.parent), '--mysqlx=OFF', '--skip-log-bin']
    redis_dir = args.redis.parent
    processes = []
    logs = []
    db = None

    def start(label, cmd, port):
        log = (work / (label+'.log')).open('wb')
        logs.append(log)
        proc = sp.Popen(cmd, cwd=work, env=env, stdout=log, stderr=sp.STDOUT, creationflags=FLAGS)
        processes.append(proc)
        wait_for(proc, port, label)
        return proc

    def redis(*params):
        return sp.check_output([redis_dir/'redis-cli.exe','-h',HOST,'-p',str(rport),'--raw',*params],
                               cwd=work,env=env,creationflags=FLAGS,timeout=6).decode().strip()

    try:
        print('Preparing isolated instances', flush=True)
        sp.run(mysql+['--initialize-insecure'],cwd=work,env=env,check=True,timeout=90,
               stdout=sp.DEVNULL,stderr=sp.PIPE,creationflags=FLAGS)
        rootpw = secrets.token_hex(24)
        apppw = secrets.token_hex(24)
        init = work/'init.sql'
        init.write_text("ALTER USER 'root'@'localhost' IDENTIFIED WITH mysql_native_password BY '"+rootpw+"';\n")
        my = start('mysql',mysql+['--bind-address='+HOST,'--port='+str(dbport),'--init-file='+str(init)],dbport)
        db = pymysql.connect(host=HOST,port=dbport,user='root',password=rootpw,autocommit=True,read_timeout=12)
        init.unlink()
        q = db.cursor()
        q.execute('SELECT @@datadir')
        check(data.samefile(q.fetchone()[0]),'Unexpected MySQL data directory')
        q.execute('CREATE DATABASE audit_hmdp CHARACTER SET utf8mb4')
        q.execute('USE audit_hmdp')
        schema(q,project)
        seed(q)
        before = snapshot(q)
        q.execute("CREATE USER 'fixture'@'localhost' IDENTIFIED WITH mysql_native_password BY %s",(apppw,))
        q.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON audit_hmdp.* TO 'fixture'@'localhost'")
        rp = start('redis',[args.redis,'--bind',HOST,'--port',str(rport),'--appendonly','no',
                            '--save','','--loglevel','warning'],rport)
        check('process_id:'+str(rp.pid) in redis('INFO','server'),'Unexpected Redis instance')
        env.update(SPRING_DATASOURCE_URL=f'jdbc:mysql://{HOST}:{dbport}/audit_hmdp?useSSL=false&serverTimezone=UTC',
                   DB_USERNAME='fixture',DB_PASSWORD=apppw,REDIS_HOST=HOST,REDIS_PORT=str(rport),
                   REDIS_PASSWORD='',RABBITMQ_HOST=HOST,RABBITMQ_PORT=str(mqport))
        print('Starting Spring Boot', flush=True)
        # Oracle's Windows javapath proxy can leave its child alive after terminate().
        settings = sp.run(['java','-XshowSettings:properties','-version'],env=env,capture_output=True,
                          check=True,creationflags=FLAGS).stderr.decode(errors='replace')
        jvm = Path(re.search(r'java\.home = (.+)',settings).group(1).strip())/'bin/java.exe'
        java = start('java',[jvm,'-Dfile.encoding=UTF-8','com.hmdp.HmDianPingApplication',
                             '--server.port='+str(httpport),'--server.address='+HOST,
                             '--spring.rabbitmq.listener.simple.auto-startup=false',
                             '--spring.rabbitmq.listener.direct.auto-startup=false',
                             '--spring.rabbitmq.dynamic=false'],httpport)
        results = []
        reports = []
        if args.holdout:
            import asyncio
            from holdout import replay
            report = asyncio.run(replay(httpport, redis, args.fault or 'control'))
            check(snapshot(q) == before and redis('DBSIZE') == '0', 'Holdout cleanup failed')
            return [], [report]
        if args.multi_replay:
            import asyncio
            from multi_replay import replay_multi
            report = asyncio.run(replay_multi(httpport,q,redis,before,snapshot,args.fault or 'control'))
            return [], [report]
        with httpx.Client(base_url=f'http://{HOST}:{httpport}',trust_env=False,timeout=12) as client:
            if args.fault:
                import asyncio
                from platform_pilot import replay
                from fault_probe import observe
                report = asyncio.run(replay(httpport,q,redis,before,snapshot))
                report['probe'] = observe(args.fault,client,q,redis)
                check(snapshot(q)==before and redis('DBSIZE')=='0','Probe cleanup failed')
                print(report['probe'])
                return [], [report]
            for i in range(3):
                check(all(p.poll() is None for p in (my,rp,java)), 'Instance stopped')
                cases = exercise(q,redis,client)
                check(snapshot(q)==before, 'Rows not restored')
                results.append(cases)
                if args.platform_pilot:
                    import asyncio
                    from platform_pilot import replay
                    reports.append(asyncio.run(replay(httpport,q,redis,before,snapshot)))
                print(f'Round {i+1}: {len(cases)} HTTP, {len(before)} tables restored, Redis empty',flush=True)
        return results, reports
    except Exception:
        for file in work.glob('*.log'):
            text = file.read_text(encoding='utf-8',errors='replace')
            for line in [s for s in text.splitlines() if 'Caused by:' in s or 'ERROR' in s or 'Fatal' in s][-5:]:
                print(file.name, line[:300])
        raise
    finally:
        for p in reversed(processes):
            if p.poll() is None:
                if p == processes[0] and db:
                    try:
                        db.cursor().execute('SHUTDOWN')
                    except pymysql.MySQLError:
                        pass
                else:
                    p.terminate()
                try:
                    p.wait(timeout=10)
                except sp.TimeoutExpired:
                    p.kill()
                    p.wait()
        if db:
            db.close()
        for log in logs:
            log.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project',required=True,type=Path)
    parser.add_argument('--mysqld',type=Path,default=Path('C:/Program Files/MySQL/MySQL Server 8.0/bin/mysqld.exe'))
    parser.add_argument('--redis',type=Path,default=Path('D:/develop/Redis-x64-5.0.14.1/redis-server.exe'))
    parser.add_argument('--output',type=Path)
    parser.add_argument('--platform-pilot',action='store_true',help='Replay local fixed cases without model calls')
    parser.add_argument('--multi-replay',action='store_true',help='Run frozen multi-agent comparison without model calls')
    parser.add_argument('--holdout', action='store_true', help='Run independent read-only contract cases')
    parser.add_argument('--fault',choices=['blog-order','type-cache','search-filter','profile-default'],help='Compile one isolated faulty variant')
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error('Use a new output file')
    if args.holdout:
        if args.multi_replay or args.platform_pilot or args.fault not in (None, 'search-filter', 'profile-default'):
            parser.error('Holdout requires its own control or fault')
    elif args.fault in ('search-filter', 'profile-default'):
        parser.error('Use --holdout with this fault')
    elif args.multi_replay:
        from multi_replay import inputs
        inputs()
    elif args.platform_pilot or args.fault:
        from platform_pilot import load_suite
        load_suite()
    with tempfile.TemporaryDirectory(prefix='hmdp-local-') as tmp:
        results, reports = run(args,Path(tmp))
    if args.output:
        with args.output.open('x',encoding='utf-8') as f:
            json.dump({'rounds':results,'platform':reports,'rows_restored':True,'redis_empty':True},f,indent=2)
