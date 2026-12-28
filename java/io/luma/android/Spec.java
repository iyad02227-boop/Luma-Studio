package io.luma.android;
import android.content.*;
import java.io.*;
import java.util.*;
import org.json.*;

final class Spec {
    static final String[] distro={"Debian","Ubuntu","Arch Linux ARM","Debian · Luma v1"};
    static final String[] release={"12 Bookworm","24.04 LTS","Rolling • experimental","12 • existing image"};
    static final String[] logos={"debian","ubuntu","arch","debian"};
    static final String[] desktop={"Terminal only","Luma","Xfce 4","LXDE","GNOME","KDE Plasma"};
    static final String[] icons={"code","chrome","vlc","gimp","git","python","writer","firefox"};
    static final String[] apps={"Visual Studio Code","Google Chrome","VLC","GIMP","Git","Python 3","LibreOffice Writer","Firefox ESR"};
    static final int[] mb={165,166,103,121,21,15,139,115};
    static final int[] disk={400,470,325,390,87,62,475,315};
    static final String[] urls={
        "https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/c6456e3451089a15330de6fa33c75d47fa1ef247/bookworm/slim/oci/blobs/rootfs.tar.gz",
        "https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-arm64.tar.gz",
        "https://mi.us.mirror.archlinuxarm.org/os/ArchLinuxARM-aarch64-latest.tar.gz",Bootstrap.URL_V1};
    static final String[] hashes={"e8aec582d9747d2837a39db4c7b4a443b1e28562159b1ad600f6237f25b83900","a91d5a93010193712d346d761372b7c9db6dfcf093893161c64ca107f05914f2","42a4eeaa038994ffd31fa173256ef2f0ef511358eeb41b9ea1f8626391b9b319",Bootstrap.HASH};
    static final long[] bytes={28154115,29936675,829367415,Bootstrap.SIZE},expanded={97237628,100784109,2112939831L,1024L<<20};
    static final String ABI=android.os.Build.SUPPORTED_ABIS[0];
    static boolean supported(int os){return ABI.equals("arm64-v8a")||os==0&&(ABI.equals("x86_64")||ABI.equals("armeabi-v7a")||ABI.equals("x86"))||os==1&&(ABI.equals("x86_64")||ABI.equals("armeabi-v7a"));}
    static{
        if(ABI.equals("x86_64")){urls[0]="https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/487d9833dca11a746bb161bf9c7d7277a17c41b3/bookworm/slim/oci/blobs/rootfs.tar.gz";hashes[0]="4f533ded413922a274cb1da49863b31e97ccade8007d1238b7644a7534bc3200";bytes[0]=28253783L;urls[1]="https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-amd64.tar.gz";hashes[1]="e77b6f10c2590cef872b33ee9f635a0e3fd1f57fb074c0e52b5c7f56147a0c86";bytes[1]=30028293L;}
        if(ABI.equals("armeabi-v7a")){urls[0]="https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/1eeb6ab5bd63cef6e10207742a59e5e1f275a990/bookworm/slim/oci/blobs/rootfs.tar.gz";hashes[0]="a126e0a0ce2b104ead657bb5f53a33d62e864479a04749d8b19c47b0d5aaceb9";bytes[0]=23965348L;urls[1]="https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-armhf.tar.gz";hashes[1]="4fcee4d278f1c5232e085a021a85e4c6cef3853557a88d98ff380b5e5d5841bb";bytes[1]=27120839L;}
        if(ABI.equals("x86")){urls[0]="https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/d7a7a6662ab88d0ce15bd03c560e2bded7135e1a/bookworm/slim/oci/blobs/rootfs.tar.gz";hashes[0]="ce502e81c411fea7dc8dc984a1aa077481403e8bf74efaf5e9f0ce2b6882a5f3";bytes[0]=29242517L;}
    }
    String id=UUID.randomUUID().toString(),name="",user="luma";
    int os=0,gui=1,mask=0,res=1,ram=0,storage=6;
    boolean sound=true,remote=false,ready=false;
    Spec(){}
    Spec(String json)throws JSONException{
        JSONObject o=new JSONObject(json);
        id=o.getString("id");name=o.getString("name");user=o.getString("user");
        os=o.getInt("os");gui=o.getInt("gui");mask=o.getInt("mask");
        sound=o.getBoolean("sound");remote=false;ready=o.optBoolean("ready");
        res=o.optInt("res",1);ram=o.optInt("ram");storage=o.optInt("storage",6);
        if(!id.matches("[a-f0-9-]{36}")||!validUser(user)||os<0||os>=4||gui<0||gui>5||gui==4||gui==5&&os==2)throw new JSONException("Invalid profile");
    }
    static boolean validUser(String u){return u.matches("[a-z][a-z0-9_-]{0,23}")&&!Arrays.asList("root","daemon","bin","nobody","www-data","system","alarm","ubuntu","messagebus").contains(u);}
    void save(Context c){
        try{
            JSONObject o=new JSONObject().put("id",id).put("name",name).put("user",user).put("os",os).put("gui",gui).put("mask",mask)
                .put("res",res).put("ram",ram).put("storage",storage).put("sound",sound).put("remote",remote).put("ready",ready);
            prefs(c).edit().putString(id,o.toString()).apply();
        }catch(JSONException e){throw new IllegalArgumentException(e);}
    }
    static SharedPreferences prefs(Context c){return c.getSharedPreferences("containers",Context.MODE_PRIVATE);}
    static List<Spec> all(Context c){
        List<Spec> result=new ArrayList<>();
        for(Object v:prefs(c).getAll().values())try{result.add(new Spec(v.toString()));}catch(Exception ignored){}
        Collections.sort(result,(a,b)->a.name.compareToIgnoreCase(b.name));return result;
    }
    File dir(Context c){return new File(c.getNoBackupFilesDir(),id);}
    boolean has(int i){return (mask&(1<<i))!=0;}
    boolean allowed(int i){return !(os==2&&i<2||os==1&&i==7);}
    long estimate(boolean installed){
        long b=(installed?expanded:bytes)[os]>>20;
        if(gui!=0&&!(os==3&&gui==1))b+=(installed?new int[]{0,920,1140,875,0,2300}:new int[]{0,300,358,285,0,650})[gui];
        if(gui!=0&&sound)b+=installed?96:31;
        if(os==2)b+=installed?350:100;
        for(int i=0;i<apps.length;i++)if(has(i))b+=(installed?disk:mb)[i];
        return b;
    }
    static String size(long mib){return mib>=1024?String.format(Locale.US,"%.2f GiB",mib/1024f):mib+" MiB";}
}
