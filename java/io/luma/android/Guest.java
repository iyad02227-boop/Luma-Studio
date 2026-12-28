package io.luma.android;
import android.content.Context;
import android.system.Os;
import android.net.*;
import android.media.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.security.SecureRandom;

final class Guest {
    final Context ctx;final Spec spec;final File base,root,tmp;
    volatile boolean stopped;volatile Process child;
    interface Log{void show(String text);}
    Guest(Context c,Spec s){
        ctx=c.getApplicationContext();spec=s;base=s.dir(ctx);root=new File(base,"linux");tmp=new File(root,"tmp");
    }
    static void clean(File f)throws IOException{
        if(Files.isDirectory(f.toPath(),LinkOption.NOFOLLOW_LINKS)){
            File[] children=f.listFiles();
            if(children==null)throw new IOException("Cannot read "+f);
            for(File x:children)clean(x);
        }
        Files.deleteIfExists(f.toPath());
    }
    void check()throws InterruptedIOException{if(stopped||Thread.currentThread().isInterrupted())throw new InterruptedIOException();}
    void copy(String a,String to)throws IOException{
        try(InputStream in=ctx.getAssets().open(a)){Files.copy(in,new File(tmp,to).toPath());}
    }
    static void field(DataOutputStream o,byte[] v)throws IOException{o.writeShort(v.length);o.write(v);}
    void reset()throws Exception{
        // 2.1 preloaded a rename shim; PRoot handles rename itself now, so drop it.
        File preload=new File(root,"etc/ld.so.preload");
        if(preload.isFile()&&new String(Files.readAllBytes(preload.toPath()),"UTF-8").trim().equals("/usr/lib/luma-rename.so")){
            Files.delete(preload.toPath());Files.deleteIfExists(new File(root,"usr/lib/luma-rename.so").toPath());
        }
        check();clean(tmp);if(!tmp.mkdir())throw new IOException("Cannot create tmp directory");
        new File(tmp,"shm").mkdir();
        ConnectivityManager cm=ctx.getSystemService(ConnectivityManager.class);
        LinkProperties lp=cm.getLinkProperties(cm.getActiveNetwork());
        StringBuilder dns=new StringBuilder("options timeout:3 attempts:2\n");
        int n=0;if(lp!=null)for(java.net.InetAddress a:lp.getDnsServers())if(!a.isLinkLocalAddress()&&n<2){dns.append("nameserver ").append(a.getHostAddress()).append("\n");n++;}
        dns.append("nameserver 1.1.1.1\n");
        Files.write(new File(tmp,"resolv").toPath(),dns.toString().getBytes());
        Files.write(new File(tmp,"hosts").toPath(),"127.0.0.1 localhost\n::1 localhost\n".getBytes());
    }
    void install(Uri picked,String secret,Bootstrap.Progress download,Bootstrap.Progress unpack,Log log)throws Exception{
        if(!base.isDirectory()&&!base.mkdirs())throw new IOException("Cannot create container folder");
        if(!root.isDirectory()){
            File stage=new File(base,"partial");clean(stage);
            long need=(spec.estimate(true)+spec.estimate(false)+360)*1048576L;
            if(base.getUsableSpace()<need)throw new IOException("Free "+Spec.size(need>>20)+" on internal storage.");
            File archive=picked==null?Bootstrap.fetch(base,download,spec.os,log):
                Bootstrap.copyLocal(base,ctx.getContentResolver().openInputStream(picked),download);
            check();if(!stage.mkdir())throw new IOException("Cannot stage root");
            Unpack.extract(new FileInputStream(archive),stage,unpack,spec.os!=3,Spec.expanded[spec.os]);
            check();
            if(!new File(stage,"usr/bin/bash").isFile())throw new IOException("Invalid image");
            if(!stage.renameTo(root))throw new IOException("Cannot finish rootfs");
            archive.delete();new File(base,"luma-v1.part").delete();
        }
        reset();copy("setup-linux.sh","setup");if(spec.gui==1)copy("luma.tar.xz","luma.tar.xz");
        log.show("Configuring packages");
        ProcessBuilder pb=builder(true,false,"/tmp/setup",""+spec.os,""+spec.gui,""+spec.mask,spec.sound?"1":"0",spec.user);
        pb.redirectErrorStream(true);start(pb);
        try(OutputStream stdin=child.getOutputStream()){stdin.write((secret+"\n").getBytes("UTF-8"));}
        try(BufferedReader reader=new BufferedReader(new InputStreamReader(child.getInputStream()))){
            String line;
            while((line=reader.readLine())!=null){check();if(!line.isEmpty())log.show(line);}
        }
        int rc=child.waitFor();check();
        if(rc!=0)throw new IOException("Setup exited "+rc+". Check the log and retry.");
        clean(tmp);tmp.mkdir();
    }
    static Process gpu;
    File gpuSocket(){return new File(ctx.getCacheDir(),"virgl.sock");}
    static synchronized void gpuStop(){if(gpu!=null){gpu.destroy();gpu=null;}}
    void gpuStart(){
        gpuStop();gpuSocket().delete();
        if(!new File(root,"etc/luma/gpu").exists())return;
        String lib=ctx.getApplicationInfo().nativeLibraryDir;
        if(!new File(lib,"libvirgl_server.so").canExecute())return;
        try{
            ProcessBuilder p=new ProcessBuilder(lib+"/libvirgl_server.so","--socket-path",gpuSocket().getPath());
            p.environment().put("LD_LIBRARY_PATH",lib);p.environment().put("TMPDIR",ctx.getCacheDir().getPath());
            p.redirectErrorStream(true);p.redirectOutput(new File(ctx.getCacheDir(),"virgl.log"));
            synchronized(Guest.class){gpu=p.start();}
            for(int i=0;i<30&&!gpuSocket().exists();i++)Thread.sleep(100);
        }catch(Exception e){gpuStop();}
    }
    ProcessBuilder builder(boolean admin,boolean usb,String... script)throws IOException{
        String lib=ctx.getApplicationInfo().nativeLibraryDir;
        if(!new File(lib,"libproot.so").canExecute())throw new IOException("Missing PRoot binary for this CPU");
        String user=admin?"root":spec.user, home=admin?"/root":"/home/"+user;
        List<String> cmd=new ArrayList<>(Arrays.asList(lib+"/libproot.so","--kill-on-exit","--sysvipc","--link2symlink","-i",admin?"0:0":"1101:1101",
          "-r",root.toString(),"-b","/dev","-b","/proc","-b","/sys","-b",tmp+"/shm:/dev/shm","-b",tmp+"/hosts:/etc/hosts!","-b",tmp+"/resolv:/etc/resolv.conf!"));
        if(usb)Collections.addAll(cmd,"-b",tmp+"/keys:/root/.ssh");
        if(ctx.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)==android.content.pm.PackageManager.PERMISSION_GRANTED){new File(root,"phone").mkdirs();Collections.addAll(cmd,"-b",android.os.Environment.getExternalStorageDirectory()+":/phone");}
        if(!admin&&gpuSocket().exists())Collections.addAll(cmd,"-b",gpuSocket()+":/tmp/.virgl");
        Collections.addAll(cmd,"-w",home,"/usr/bin/env","-i","PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin","HOME="+home,"USER="+user,"LOGNAME="+user,"TERM=xterm-256color","/bin/bash");
        Collections.addAll(cmd,script);
        ProcessBuilder pb=new ProcessBuilder(cmd).directory(base);
        Map<String,String> env=pb.environment();
        // PRoot needs the SONAME libtalloc.so.2. A link avoids LD_PRELOAD leaking into the guest.
        File links=new File(ctx.getCacheDir(),"hostlib");links.mkdirs();
        java.nio.file.Path talloc=new File(links,"libtalloc.so.2").toPath();
        Files.deleteIfExists(talloc);Files.createSymbolicLink(talloc,Paths.get(lib,"libtalloc.so"));
        env.remove("LD_PRELOAD");env.put("LD_LIBRARY_PATH",links+":"+lib);
        env.put("PROOT_LOADER",lib+"/libloader.so");env.put("PROOT_NO_SECCOMP","1");
        env.put("PROOT_TMP_DIR",ctx.getCacheDir().getAbsolutePath());env.put("TMPDIR",ctx.getCacheDir().getAbsolutePath());
        return pb;
    }
    void apt(String name,boolean remove,Log log)throws Exception{
        reset();
        String get="apt-get -y --no-install-recommends",run;
        if(name.equals("opencode"))run=remove?"npm uninstall -g --prefix /usr/local opencode-ai":get+" update && "+get+" install nodejs npm ca-certificates && npm install -g --prefix /usr/local opencode-ai";
        else if(name.equals("brave-browser")&&!remove)run=get+" update && "+get+" install curl ca-certificates && mkdir -p /etc/apt/keyrings && curl -fsSL --retry 5 --retry-all-errors --retry-delay 3 https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg -o /etc/apt/keyrings/brave.gpg && echo 'deb [signed-by=/etc/apt/keyrings/brave.gpg] https://brave-browser-apt-release.s3.brave.com/ stable main' >/etc/apt/sources.list.d/brave.list && "+get+" update && "+get+" install brave-browser";
        else if(name.equals("antigravity")&&!remove)run=get+" update && "+get+" install curl ca-certificates && mkdir -p /etc/apt/keyrings && curl -fsSL --retry 5 --retry-all-errors --retry-delay 3 https://us-central1-apt.pkg.dev/doc/repo-signing-key.gpg -o /etc/apt/keyrings/antigravity.asc && echo 'deb [signed-by=/etc/apt/keyrings/antigravity.asc] https://us-central1-apt.pkg.dev/projects/antigravity-auto-updater-dev/ antigravity-debian main' >/etc/apt/sources.list.d/antigravity.list && "+get+" update && "+get+" install antigravity";
        else if(remove)run=get+" remove "+name+" && "+get+" autoremove";
        else if(name.equals("code"))run=get+" update && "+get+" install curl ca-certificates && mkdir -p /etc/apt/keyrings && curl -fsSL --retry 5 --retry-all-errors --retry-delay 3 https://packages.microsoft.com/keys/microsoft.asc -o /etc/apt/keyrings/luma-ms.asc && echo 'deb [signed-by=/etc/apt/keyrings/luma-ms.asc] https://packages.microsoft.com/repos/code stable main' >/etc/apt/sources.list.d/luma-code.list && "+get+" update && "+get+" install code";
        else if(name.equals("google-chrome-stable"))run=get+" update && "+get+" install curl ca-certificates && curl -fsSL --retry 5 --retry-all-errors --retry-delay 3 https://dl.google.com/linux/direct/google-chrome-stable_current_$(dpkg --print-architecture).deb -o /tmp/c.deb && "+get+" install /tmp/c.deb";
        else run=get+" update && "+get+" install "+name;
        if(!remove&&(name.equals("code")||name.equals("google-chrome-stable")||name.equals("brave-browser")||name.equals("chromium")||name.equals("antigravity")))
            run+=" && for f in /usr/share/applications/*.desktop; do case \"$f\" in *chrom*|*brave*|*code*|*antigravity*) sed -i '/^Exec=/{/--no-sandbox/!s/^Exec=[^ ]*/& --no-sandbox/}' \"$f\";; esac; done";
        ProcessBuilder pb=builder(true,false,"-c","export DEBIAN_FRONTEND=noninteractive; dpkg --configure -a && "+run);pb.redirectErrorStream(true);start(pb);
        try(BufferedReader r=new BufferedReader(new InputStreamReader(child.getInputStream()))){
            for(String x;(x=r.readLine())!=null;){check();log.show(x);}
        }
        int rc=child.waitFor();check();if(rc!=0)throw new IOException(rc==6?"Could not reach the download server. Check your connection and try again.":"Installation failed (code "+rc+"). Try again; see the log above.");
    }
    interface Count{void at(long bytes);}
    void export(Uri target,Count count)throws Exception{
        reset();
        Files.write(new File(root,"etc/luma/backup.json").toPath(),new org.json.JSONObject()
            .put("name",spec.name).put("user",spec.user).put("os",spec.os).put("gui",spec.gui).put("mask",spec.mask)
            .put("sound",spec.sound).toString().getBytes("UTF-8"));
        ProcessBuilder pb=builder(true,false,"-c","cd / && exec tar --format=gnu --hard-dereference --exclude='./proc/*' --exclude='./sys/*' --exclude='./dev/*' --exclude='./tmp/*' --exclude='./run/*' -czf - .");
        File errors=new File(base,"export.log");pb.redirectError(errors);start(pb);
        boolean done=false;
        try(InputStream in=child.getInputStream();OutputStream out=ctx.getContentResolver().openOutputStream(target,"wt")){
            byte[] b=new byte[131072];long total=0;
            for(int n;(n=in.read(b))!=-1;){check();out.write(b,0,n);total+=n;count.at(total);}
            int rc=child.waitFor();check();
            if(rc!=0)throw new IOException("Export failed ("+rc+"): "+new String(Files.readAllBytes(errors.toPath()),"UTF-8"));
            done=true;
        }finally{
            if(!done)try{android.provider.DocumentsContract.deleteDocument(ctx.getContentResolver(),target);}catch(Exception ignored){}
        }
    }
    void restore(Uri source,Count count)throws Exception{
        if(!base.mkdirs())throw new IOException("Cannot create container folder");
        boolean done=false;
        try{
            File stage=new File(base,"partial");if(!stage.mkdir())throw new IOException("Cannot stage root");
            try(InputStream in=ctx.getContentResolver().openInputStream(source)){
                Unpack.extract(in,stage,(n,t)->{check2();count.at(n);},true,0);
            }
            org.json.JSONObject o=new org.json.JSONObject(new String(Files.readAllBytes(new File(stage,"etc/luma/backup.json").toPath()),"UTF-8"));
            spec.name=o.getString("name");spec.user=o.getString("user");spec.os=o.getInt("os");spec.gui=o.getInt("gui");
            spec.mask=o.getInt("mask");spec.sound=o.getBoolean("sound");
            if(!Spec.validUser(spec.user)||spec.os<0||spec.os>3||spec.gui<0||spec.gui>3)throw new IOException("Invalid backup");
            check();if(!stage.renameTo(root))throw new IOException("Cannot finish import");
            spec.ready=true;spec.save(ctx);done=true;
        }finally{if(!done)clean(base);}
    }
    void check2(){if(stopped)throw new java.util.concurrent.CancellationException();}
    synchronized void start(ProcessBuilder b)throws IOException{check();child=b.start();}
    ProcessBuilder prepare(boolean terminal,boolean admin,String key)throws Exception{
        reset();copy("session.sh","session");
        byte[] cookie=new byte[16];new SecureRandom().nextBytes(cookie);
        try(DataOutputStream o=new DataOutputStream(new FileOutputStream(new File(tmp,"authority")))){
            o.writeShort(65535);field(o,new byte[0]);field(o,"41".getBytes());field(o,"MIT-MAGIC-COOKIE-1".getBytes());field(o,cookie);
        }
        return builder(admin||key!=null,key!=null,"/tmp/session",""+spec.gui,terminal?"bash":"gui",Rfb.W+"x"+Rfb.H,spec.sound?(key==null?"1":"2"):"0",""+spec.ram);
    }
    void checkCancel(){if(stopped)throw new java.util.concurrent.CancellationException();}
    void sound(Log log){
        Thread audio=new Thread(()->{
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
            AudioTrack track=null;byte[] buf=new byte[8192];
            try(InputStream in=child.getInputStream()){
                int n;while(!stopped&&(n=in.read(buf))>0){
                    if(track==null){
                        int min=AudioTrack.getMinBufferSize(44100,AudioFormat.CHANNEL_OUT_STEREO,AudioFormat.ENCODING_PCM_16BIT);
                        track=new AudioTrack(AudioManager.STREAM_MUSIC,44100,AudioFormat.CHANNEL_OUT_STEREO,AudioFormat.ENCODING_PCM_16BIT,Math.max(32768,min*3),AudioTrack.MODE_STREAM);
                        track.play();log.show("PulseAudio connected");
                    }
                    for(int off=0;off<n;){int used=track.write(buf,off,n-off);if(used<=0)break;off+=used;}
                }
            }catch(Exception e){if(!stopped)log.show("Audio: "+e.getMessage());}
            finally{if(track!=null)track.release();}
        },"Luma audio");audio.setDaemon(true);audio.start();
    }
    Rfb connect()throws Exception{
        for(int i=0;i<600&&!stopped&&child.isAlive();i++){
            LocalSocket s=new LocalSocket();
            try{
                s.connect(new LocalSocketAddress(new File(tmp,"rfb").getAbsolutePath(),LocalSocketAddress.Namespace.FILESYSTEM));
                return new Rfb(s,s.getInputStream(),s.getOutputStream());
            }catch(IOException e){s.close();Thread.sleep(100);}
        }
        throw new IOException("X11 did not start. See session log.");
    }
    synchronized void stop(){stopped=true;if(child!=null&&child.isAlive())child.destroy();}
}
