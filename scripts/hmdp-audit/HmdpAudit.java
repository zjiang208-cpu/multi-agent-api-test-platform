import com.hmdp.controller.*;
import com.hmdp.service.impl.*;
import com.hmdp.config.WebExceptionAdvice;
import com.hmdp.utils.*;
import com.hmdp.dto.*;
import com.hmdp.entity.*;
import org.springframework.test.web.servlet.*;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.http.converter.json.MappingJackson2HttpMessageConverter;
import com.fasterxml.jackson.annotation.JsonInclude;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
/** Local MVC characterization checks. No application context, DB, Redis or network. */
public class HmdpAudit {
 static MockMvc mvc;
 static void check(boolean login, MockHttpServletRequestBuilder req,int status,String part)throws Exception{
  if(login){UserDTO u=new UserDTO();u.setId(7L);u.setNickName("fixture");UserHolder.saveUser(u);}
  try{
   MvcResult res=mvc.perform(req).andReturn();
   String body=res.getResponse().getContentAsString();
   int code=res.getResponse().getStatus();
   System.out.println("AUDIT "+res.getRequest().getMethod()+" "+res.getRequest().getRequestURI()+" "+code+" "+body);
   if(code!=status||!body.contains(part))throw new AssertionError("Unexpected result");
  }finally{UserHolder.removeUser();}
 }
 public static void main(String[] args)throws Exception{
  ShopTypeController t=new ShopTypeController();
  ReflectionTestUtils.setField(t,"typeService",new ShopTypeServiceImpl(){
   public Result queryTypeList(){return Result.ok(java.util.Collections.emptyList());}
  });
  VoucherController v=new VoucherController();
  ReflectionTestUtils.setField(v,"voucherService",new VoucherServiceImpl());
  MappingJackson2HttpMessageConverter json=new MappingJackson2HttpMessageConverter();
  json.getObjectMapper().setSerializationInclusion(JsonInclude.Include.NON_NULL);
  ShopController shop=new ShopController();
  ReflectionTestUtils.setField(shop,"shopService",new ShopServiceImpl(){
   public Result queryById(Long id){
    Shop fixture=new Shop();
    fixture.setId(id);
    return Result.ok(fixture);
   }
  });
  mvc=MockMvcBuilders.standaloneSetup(shop,t,v,new BlogController(),new UserController())
    .setMessageConverters(json).setControllerAdvice(new WebExceptionAdvice()).addInterceptors(new LoginInterceptor()).build();
  check(false,get("/shop/1"),200,"\"data\":{\"id\":1}");
  check(false,get("/shop/0"),200,"shop id is invalid");
  check(false,get("/shop/of/type?typeId=0"),200,"typeId must");
  check(false,get("/shop/of/type?typeId=1&current=0"),200,"current must");
  check(false,get("/shop/of/type"),400,"");
  check(false,get("/shop/of/type?typeId=x"),400,"invalid type");
  check(false,get("/shop-type/list"),200,"[]");
  check(false,get("/voucher/-1"),200,"voucherId is invalid");
  check(false,get("/blog/hot?current=0"),200,"current must");
  check(false,get("/blog/0"),200,"blogId is invalid");
  check(false,get("/user/me"),401,"");
  check(true,get("/user/me"),200,"fixture");
  check(false,post("/shop-type"),401,"");
  check(true,post("/shop-type").contentType("application/json").content("{}"),200,"name is invalid");
  check(true,post("/shop-type").contentType("application/json").content("{\"name\":\"test\",\"sort\":-1}"),200,"sort is invalid");
  check(false,delete("/shop-type/1"),401,"");
  check(true,delete("/shop-type/0"),200,"id is invalid");
  check(false,put("/user/info"),401,"");
  check(true,put("/user/info").contentType("application/json"),400,"Request body is invalid");
  check(true,put("/user/info").contentType("application/json").content("{"),400,"Request body is invalid");
  check(true,put("/user/info").contentType("application/json").content("null"),400,"Request body is invalid");
  check(true,put("/user/info").contentType("application/json").content("{\"city\":\""+String.join("",java.util.Collections.nCopies(65,"a"))+"\"}"),200,"user info is too long");
  check(true,put("/user/info").contentType("application/json").content("{\"birthday\":\"x\"}"),400,"Request body is invalid");
 }
}
