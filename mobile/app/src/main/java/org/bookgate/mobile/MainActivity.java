package org.bookgate.mobile;

import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.net.Uri;
import android.webkit.*;
import android.provider.OpenableColumns;
import android.database.Cursor;
import android.widget.Toast;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.util.UUID;
import java.util.concurrent.*;
import java.nio.charset.StandardCharsets;

public final class MainActivity extends Activity {
    private static final String HOST="appassets.androidplatform.net";
    private WebView page;
    private LocalKey key;
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private volatile byte[] imported;
    private String note;
    private static final int PICK=11, SAVE=12;

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        key=new LocalKey(this);
        page=new WebView(this);
        WebSettings settings=page.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        page.addJavascriptInterface(new Device(),"BookgateDevice");
        page.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest req){
                Uri u=req.getUrl();
                if(req.isForMainFrame()&&req.hasGesture()&&"https".equals(u.getScheme())&&!HOST.equals(u.getHost())){
                    try{startActivity(new Intent(Intent.ACTION_VIEW,u));}
                    catch(Exception e){toast("请先安装浏览器。");}
                }
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
                Uri u=req.getUrl();
                if("https".equals(u.getScheme())&&"api.deepseek.com".equals(u.getHost())&&!req.isForMainFrame())return null;
                if(HOST.equals(u.getHost())&&"https".equals(u.getScheme())){
                    String path=u.getPath();
                    if("/import.json".equals(path)&&imported!=null)
                        return new WebResourceResponse("application/json","utf-8",new ByteArrayInputStream(imported));
                    if(path!=null&&!path.contains("..")&&path.matches("/[a-zA-Z0-9./_-]+")){
                        String mime=path.endsWith("js")?"application/javascript":path.endsWith(".css")?"text/css":
                            path.endsWith(".html")?"text/html":path.endsWith(".png")?"image/png":"application/json";
                        try{return new WebResourceResponse(mime,"utf-8",getAssets().open(path.substring(1)));}
                        catch(IOException ignored){}
                    }
                }
                return new WebResourceResponse("text/plain","utf-8",null);
            }
        });
        setContentView(page);
        page.loadUrl("https://"+HOST+"/index.html");
    }

    private void toast(String msg){runOnUiThread(()->Toast.makeText(this,msg,Toast.LENGTH_SHORT).show());}
    public final class Device {
        @JavascriptInterface public String readKey(){
            try{return key.isSaved()?key.read():"";}catch(Exception e){return "";}
        }
        @JavascriptInterface public boolean saveKey(String value){
            try{key.save(value);return true;}catch(Exception e){return false;}
        }
        @JavascriptInterface public void pick(){
            runOnUiThread(()->{
                Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                i.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"application/epub+zip","application/pdf","application/octet-stream","application/zip","text/plain"});
                startActivityForResult(i,PICK);
            });
        }
        @JavascriptInterface public void exportNote(String text){
            runOnUiThread(()->{
                note=text;
                startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("text/plain")
                     .putExtra(Intent.EXTRA_TITLE,"读书笔记.txt"),SAVE);
            });
        }
    }
    private void notifyPage(String error){
        runOnUiThread(()->{if(!isDestroyed())page.evaluateJavascript("fromDevice("+org.json.JSONObject.quote(error)+")",null);});
    }
    @Override public void onActivityResult(int code,int result,Intent data){
        super.onActivityResult(code,result,data);
        if(result!=RESULT_OK||data==null||data.getData()==null)return;
        Uri uri=data.getData();
        if(code==SAVE&&note!=null){
            final String text=note;
            io.execute(()->{
                try(OutputStream o=getContentResolver().openOutputStream(uri,"wt")){
                    o.write(text.getBytes(StandardCharsets.UTF_8));toast("笔记已导出。");
                }catch(Exception e){toast("保存失败，请重新选择位置。");}
            });
        }else if(code==PICK){
            page.evaluateJavascript("lock(true);statusText('正在本机读取…')",null);
            io.execute(()->readBook(uri));
        }
    }
    private void readBook(Uri uri){
        File root=new File(getCacheDir(),"read-"+UUID.randomUUID());
        try{
            String name="电子书.epub";
            try(Cursor c=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
                if(c!=null&&c.moveToFirst()&&c.getString(0)!=null)name=c.getString(0);
            }
            if(!root.mkdir())throw new IOException();
            String lower=name.toLowerCase(java.util.Locale.ROOT);
            String ext=lower.endsWith(".pdf")||"application/pdf".equals(getContentResolver().getType(uri))?".pdf":lower.endsWith(".txt")?".txt":".epub";
            File f=new File(root,"source"+ext);
            try(InputStream in=getContentResolver().openInputStream(uri);OutputStream out=new FileOutputStream(f)){
                byte[] block=new byte[32768];int count,total=0;
                while((count=in.read(block))!=-1){
                    total+=count;
                    if(total>64*1024*1024){notifyPage("文件超过六十四兆，请换小一些的版本。");return;}
                    out.write(block,0,count);
                }
            }
            if(!Python.isStarted())Python.start(new AndroidPlatform(this));
            imported=Python.getInstance().getModule("mobile_core").callAttr("reader_import",f.getAbsolutePath(),root.getAbsolutePath(),name)
                .toString().getBytes(StandardCharsets.UTF_8);
            notifyPage("");
        }catch(Exception e){
            notifyPage(String.valueOf(e.getMessage()).contains("扫描版")?"扫描版没有文字层，请换文字版。":"读取失败，请检查文件格式和加密状态。");
        }finally{clearTemp(root);}
    }
    private void clearTemp(File f){
        File[] files=f.listFiles();
        if(files!=null)for(File child:files)clearTemp(child);
        f.delete();
    }
    @Override public void onDestroy(){io.shutdown();page.destroy();super.onDestroy();}
}
