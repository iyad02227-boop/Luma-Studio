package io.luma.android;
import android.app.*;
import android.content.*;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import java.io.*;
import java.net.*;
import org.json.*;
/** Checks GitHub Releases and installs a newer APK after the user confirms. */
final class Updater {
    static final String API="https://api.github.com/repos/iyad02227-boop/Luma-Studio/releases/latest";
    static final String ACTION="io.luma.studio.INSTALL_STATUS";
    private static boolean busy;
    static void check(Activity a,boolean manual){
        if(busy){if(manual)say(a,"Already checking...");return;}
        busy=true;
        new Thread(()->{
            try{
                HttpURLConnection c=open(API);
                if(c.getResponseCode()!=200){if(manual)say(a,"Update check failed: HTTP "+c.getResponseCode());busy=false;return;}
                ByteArrayOutputStream o=new ByteArrayOutputStream();
                try(InputStream in=c.getInputStream()){copy(in,o);}
                JSONObject r=new JSONObject(o.toString("UTF-8"));
                String tag=r.getString("tag_name").replaceFirst("^v","");
                if(!newer(tag,a.getPackageManager().getPackageInfo(a.getPackageName(),0).versionName)){if(manual)say(a,"You have the latest version.");busy=false;return;}
                JSONArray files=r.getJSONArray("assets");
                for(int i=0;i<files.length();i++){
                    JSONObject f=files.getJSONObject(i);
                    if(!f.getString("name").endsWith(".apk"))continue;
                    String url=f.getString("browser_download_url");long size=f.getLong("size");
                    a.runOnUiThread(()->{if(a.isFinishing()){busy=false;return;}
                        new AlertDialog.Builder(a).setTitle("Update available: "+tag)
                            .setMessage(r.optString("body")+"\n\nSize: "+size/1048576+" MB. Installing restarts the app, so save your work in Linux first.")
                            .setPositiveButton("Update",(d,w)->install(a,url,size)).setNegativeButton("Later",null).setOnDismissListener(d->busy=false).show();});
                    return;
                }
                if(manual)say(a,"The latest release has no APK yet.");busy=false;
            }catch(Exception e){busy=false;if(manual)say(a,"Update check failed: "+e.getMessage());}
        }).start();
    }
    static boolean newer(String x,String y){
        String[] a=x.split("-")[0].split("\\."),b=y.split("-")[0].split("\\.");
        for(int i=0;i<Math.max(a.length,b.length);i++){
            int p=i<a.length?Integer.parseInt(a[i]):0,q=i<b.length?Integer.parseInt(b[i]):0;
            if(p!=q)return p>q;
        }
        return false;
    }
    static HttpURLConnection open(String u)throws IOException{
        HttpURLConnection c=(HttpURLConnection)new URL(u).openConnection();
        c.setConnectTimeout(15000);c.setReadTimeout(30000);c.setRequestProperty("User-Agent","LumaStudio");
        return c;
    }
    static void copy(InputStream in,OutputStream out)throws IOException{
        byte[] b=new byte[65536];for(int n;(n=in.read(b))!=-1;)out.write(b,0,n);
    }
    static void say(Activity a,String s){a.runOnUiThread(()->android.widget.Toast.makeText(a,s,android.widget.Toast.LENGTH_LONG).show());}
    static void install(Activity a,String url,long size){
        if(!a.getPackageManager().canRequestPackageInstalls()){
            say(a,"Allow installs from Luma Studio, then reopen the app.");
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+a.getPackageName())));
            return;
        }
        say(a,"Downloading update...");
        new Thread(()->{
            PackageInstaller pi=a.getPackageManager().getPackageInstaller();
            int id=-1;
            try{
                PackageInstaller.SessionParams p=new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
                p.setAppPackageName(a.getPackageName());
                id=pi.createSession(p);
                try(PackageInstaller.Session s=pi.openSession(id)){
                    try(InputStream in=open(url).getInputStream();OutputStream out=s.openWrite("apk",0,size)){copy(in,out);s.fsync(out);}
                    Context app=a.getApplicationContext();
                    app.registerReceiver(new BroadcastReceiver(){
                        public void onReceive(Context c,Intent i){
                            int st=i.getIntExtra(PackageInstaller.EXTRA_STATUS,-1);
                            if(st==PackageInstaller.STATUS_PENDING_USER_ACTION){
                                Intent ask=i.getParcelableExtra(Intent.EXTRA_INTENT);
                                a.startActivity(ask);return;
                            }
                            if(st!=PackageInstaller.STATUS_SUCCESS)say(a,"Update not installed: "+i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
                            c.unregisterReceiver(this);
                        }
                    },new IntentFilter(ACTION));
                    int flags=PendingIntent.FLAG_UPDATE_CURRENT|(Build.VERSION.SDK_INT>=31?PendingIntent.FLAG_MUTABLE:0);
                    s.commit(PendingIntent.getBroadcast(app,id,new Intent(ACTION).setPackage(app.getPackageName()),flags).getIntentSender());
                }
            }catch(Exception e){
                if(id>=0)try{pi.abandonSession(id);}catch(Exception ignored){}
                say(a,"Update failed: "+e.getMessage());
            }
        }).start();
    }
}
