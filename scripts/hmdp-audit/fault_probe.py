"""Single fault per temporary build. Never edit the Java project."""
import secrets


def mutated_source(files, work, fault):
    if fault == 'blog-order':
        name, marker = 'BlogController.java', 'public Result queryHotBlog('
        old, new = '.orderByDesc("id")', '.orderByAsc("id")'
    elif fault == 'search-filter':
        name, marker = 'ShopController.java', 'public Result queryShopByName('
        old, new = '.like(StrUtil.isNotBlank(keyword), "name", keyword)', '.like(false, "name", keyword)'
    elif fault == 'profile-default':
        name, marker = 'UserController.java', 'public Result info('
        old = 'info.setUserId(userId);\n            info.setFans(0);'
        new = old.replace('setFans(0)', 'setFans(1)')
    elif fault == 'type-cache':
        name, marker = 'ShopTypeServiceImpl.java', 'public Result createType('
        old = 'stringRedisTemplate.delete(RedisConstants.CACHE_SHOP_TYPE_KEY);'
        new = '// fault: skip type-list invalidation on creation'
    else:
        raise ValueError(fault)
    source, = [p for p in files if p.name == name]
    text = source.read_text(encoding='utf-8')
    start = text.index(marker)
    stop = text.index('\n    }',start)
    if text[start:stop].count(old)!=1:
        raise ValueError('Source changed, review mutation')
    target = work / name
    target.write_text(text[:start]+text[start:stop].replace(old,new)+text[stop:],encoding='utf-8')
    return [target if f == source else f for f in files]


def observe(fault, client, q, redis):
    if fault=='blog-order':
        ids = [item['id'] for item in client.get('/blog/hot').raise_for_status().json()['data']]
        return dict(fault=fault, observed_ids=ids, manual_detected=ids!=list(range(12,2,-1)))
    token = secrets.token_hex(20)
    session = 'login:token:'+token
    redis('HSET',session,'id','1','nickName','Alpha','icon','a.png')
    client.get('/shop-type/list').raise_for_status()
    key = 'cache:shopType'
    if redis('EXISTS',key)!='1':
        raise RuntimeError('Cold cache did not populate')
    tid = client.post('/shop-type',headers={'authorization':token},json={'name':'Probe'}).raise_for_status().json()['data']['id']
    q.execute("SELECT COUNT(*) FROM tb_shop_type WHERE id=%s AND name='Probe'",(tid,))
    if q.fetchone()!=(1,):
        raise RuntimeError('Insert not committed')
    stale = redis('EXISTS',key)=='1'
    missing = tid not in [x['id'] for x in client.get('/shop-type/list').raise_for_status().json()['data']]
    q.execute("DELETE FROM tb_shop_type WHERE id=%s AND name='Probe'",(tid,))
    redis('DEL',session,key)
    return dict(fault=fault, cache_retained=stale, new_row_missing=missing, manual_detected=stale and missing)
