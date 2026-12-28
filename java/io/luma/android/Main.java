package io.luma.android;
import io.luma.studio.R;
import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

public class Main extends Panel {
    final ExecutorService worker=Executors.newSingleThreadExecutor();
    volatile Guest guest;
    volatile Rfb client;
    volatile Thread running;
    volatile Terminal tty;
    boolean active;
    final StringBuilder log=new StringBuilder();
    long last;
    String phase="";
    public void onCreate(Bundle b){
        super.onCreate(b);startLog();
        getWindow().setStatusBarColor(bg);getWindow().setNavigationBarColor(bg);
        line("Luma Studio  /  "+Build.MODEL+"  /  API "+Build.VERSION.SDK_INT+"  /  "+Build.SUPPORTED_ABIS[0]);
        home();
    }
    synchronized void line(String msg){log.append(msg).append('\n');save(msg);if(log.length()>12000)log.delete(0,log.length()-9500);}
    private void save(String msg){
        File f=new File(getFilesDir(),"session.log");
        if(f.length()>200000)f.renameTo(new File(getFilesDir(),"session.old.log"));
        try(Writer w=new OutputStreamWriter(new FileOutputStream(f,true),"UTF-8")){
            w.write(new java.text.SimpleDateFormat("MM-dd HH:mm:ss ",Locale.US).format(new Date())+msg+"\n");
        }catch(IOException ignored){}
    }
    private void startLog(){
        try{
            File f=new File(getFilesDir(),"session.log");
            if(f.exists()){String old=new String(java.nio.file.Files.readAllBytes(f.toPath()),"UTF-8");log.append(old.substring(Math.max(0,old.length()-8000)));}
            line("=== Luma "+getPackageManager().getPackageInfo(getPackageName(),0).versionName+" | "+Build.MANUFACTURER+" "+Build.MODEL+" | Android API "+Build.VERSION.SDK_INT+" | "+Build.SUPPORTED_ABIS[0]);
            if(Build.VERSION.SDK_INT>=30)for(android.app.ApplicationExitInfo x:getSystemService(android.app.ActivityManager.class).getHistoricalProcessExitReasons(null,0,3))
                line("Earlier app exit: reason="+x.getReason()+" status="+x.getStatus()+" "+x.getDescription());
        }catch(Exception e){line(e.toString());}
        Thread.UncaughtExceptionHandler before=Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t,e)->{line("CRASH "+android.util.Log.getStackTraceString(e));if(before!=null)before.uncaughtException(t,e);});
    }
    void report(){
        String data;synchronized(this){data=log.toString();}
        getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Luma",data));
        String found="?";try{found=getPackageManager().getPackageInfo(getPackageName(),0).versionName;}catch(Exception ignored){}final String version=found;
        String body="**Describe the problem / اشرح المشكلة:**\n\n\n**Device:** "+Build.MANUFACTURER+" "+Build.MODEL+"\n**Android API:** "+Build.VERSION.SDK_INT+"\n**CPU:** "+Build.SUPPORTED_ABIS[0]+"\n**Luma:** "+version+"\n\n```\n"+data.substring(Math.max(0,data.length()-2500))+"\n```\n";
        new android.app.AlertDialog.Builder(this).setTitle("Report a problem").setMessage("A public GitHub issue opens with the end of your log. Remove anything private before you submit. The full log is copied to the clipboard.")
            .setPositiveButton("Open GitHub",(d,i)->{try{startActivity(new Intent(Intent.ACTION_VIEW,android.net.Uri.parse("https://github.com/iyad02227-boop/Luma-Studio/issues/new?labels=bug&title="+android.net.Uri.encode("Problem on "+Build.MODEL+" ("+version+")")+"&body="+android.net.Uri.encode(body))));}catch(Exception e){line(e.toString());}})
            .setNegativeButton("Cancel",null).show();
    }
    synchronized void details(){
        String data="Slide to move • Tap to click • Two-finger tap for right click • Hold and drag • Scroll with two fingers. Hold the keyboard icon for shortcuts. Pinch to resize terminal text.\n\n"+log;
        new AlertDialog.Builder(this).setTitle("Session log").setMessage(data).setNegativeButton("Close",null)
            .setPositiveButton("Copy",(d,i)->getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Luma",data))).show();
    }
    
    void measure(Spec s,TextView result){
        worker.execute(()->{
            final long[] bytes={0};
            try{
                java.nio.file.Files.walkFileTree(s.dir(this).toPath(),new java.nio.file.SimpleFileVisitor<java.nio.file.Path>(){
                    public java.nio.file.FileVisitResult visitFile(java.nio.file.Path p,java.nio.file.attribute.BasicFileAttributes info){
                        if(info.isRegularFile())bytes[0]+=info.size();
                        return Thread.currentThread().isInterrupted()?java.nio.file.FileVisitResult.TERMINATE:java.nio.file.FileVisitResult.CONTINUE;
                    }
                });
                runOnUiThread(()->{
                    if(!result.isAttachedToWindow())return;
                    boolean over=bytes[0]>=((long)s.storage<<30);
                    result.setText((over?"Above warning level  ·  ":"Files  ·  ")+Spec.size(bytes[0]>>20));
                    result.setTextColor(over?0xffffb1a2:green);
                });
            }catch(IOException e){runOnUiThread(()->result.setText("Unable to measure all files"));}
        });
    }
    void remove(Spec s){
        if(active)return;active=true;worker.execute(()->{
            try{
                Guest.clean(s.dir(this));Spec.prefs(this).edit().remove(s.id).apply();
            }catch(Exception ex){line(ex.toString());runOnUiThread(()->note("Could not remove all files. See log."));}
            finally{runOnUiThread(()->{active=false;home();});}
        });
    }
    void pkg(Spec s,String name,boolean remove){
        if(active){note("Stop the running session first.");return;}
        active=true;progress(s);Guest g=guest=new Guest(this,s);phase="";
        try{startForegroundService(new Intent(this,RunService.class));}catch(Exception e){line(e.toString());}
        worker.execute(()->{
            running=Thread.currentThread();boolean ok=false;
            try{g.apt(name,remove,x->{line(x);update(g,remove?"Removing":"Installing",0,0);});ok=true;}
            catch(Exception e){if(!g.stopped)line(e.toString());}
            finally{
                running=null;Thread.interrupted();boolean done=ok;g.stop();
                runOnUiThread(()->{
                    if(guest!=g||isDestroyed())return;
                    guest=null;active=false;stopService(new Intent(this,RunService.class));
                    if(done){note(remove?"Removed":"Installed");store(s,remove,"");}else{home();details();}
                });
            }
        });
    }
    void exportTo(Spec s,Uri target){transfer(s,target,true);}
    void importFrom(Uri source){Spec s=new Spec();s.name="Imported";transfer(s,source,false);}
    void transfer(Spec s,Uri uri,boolean export){
        if(active){note("Stop the running session first.");return;}
        active=true;progress(s);Guest g=guest=new Guest(this,s);phase="";
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        try{startForegroundService(new Intent(this,RunService.class));}catch(Exception e){line(e.toString());}
        worker.execute(()->{
            running=Thread.currentThread();boolean ok=false;
            try{
                if(export)g.export(uri,n->update(g,"Exporting",n,0));
                else g.restore(uri,n->update(g,"Importing",n,0));
                ok=true;
            }catch(Exception e){if(!g.stopped)line(android.util.Log.getStackTraceString(e));}
            finally{
                running=null;Thread.interrupted();boolean done=ok;g.stop();
                runOnUiThread(()->{
                    if(guest!=g||isDestroyed())return;
                    guest=null;active=false;stopService(new Intent(this,RunService.class));
                    getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                    home();if(done)note(export?"Export complete":"Import complete");else details();
                });
            }
        });
    }
    void update(Guest g,String title,long n,long total){
        g.checkCancel();
        long now=SystemClock.elapsedRealtime();
        if(!phase.equals(title)){phase=title;line(title);}else if(now-last<240)return;
        last=now;
        final String tail;
        synchronized(this){tail=log.substring(Math.max(0,log.length()-440));}
        runOnUiThread(()->{
            if(guest!=g||g.stopped)return;
            bar.setIndeterminate(total==0);int pct=total>0?(int)Math.min(100,100*n/total):0;
            if(total>0)bar.setProgress(pct);
            status.setText(total==0?title:title+"   "+pct+"%   ·   "+Spec.size(n>>20));detail.setText(tail);
        });
    }
    void run(Spec s,int mode,String pass,Uri picked,String key){
        if(active)return;
        if(!Spec.supported(s.os)){note(Spec.distro[s.os]+" is not available for "+Spec.ABI+". Choose Debian or Ubuntu.");return;}
        active=true;password="";progress(s);
        boolean setup=mode==0, desktop=mode==2||mode==4;
        if(mode==4){
            Rfb.W=new int[]{1024,1280,1536}[s.res];
            Rfb.H=Rfb.W*9/16;
        }else if(desktop){
            android.util.DisplayMetrics metrics=new android.util.DisplayMetrics();
            getWindowManager().getDefaultDisplay().getRealMetrics(metrics);
            Rfb.H=new int[]{576,680,840}[s.res];
            Rfb.W=Math.min(1920,Math.max(960,Math.round(Rfb.H*(float)Math.max(metrics.widthPixels,metrics.heightPixels)/Math.min(metrics.widthPixels,metrics.heightPixels)/8)*8));
            setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        }
        Guest g=guest=new Guest(this,s);
        if(setup&&!s.ready)s.save(this);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        try{startForegroundService(new Intent(this,RunService.class));}catch(Exception e){line(e.toString());}
        line("Container: "+s.name);phase="";
        worker.execute(()->{
            running=Thread.currentThread();Rfb conn=null;boolean ok=false;
            try{
                if(setup){
                    update(g,"Checking storage",0,0);
                    g.install(picked,pass,(n,t)->update(g,n==t?"Verifying":picked==null?"Downloading":"Importing",n,n==t?0:t),
                        (n,t)->update(g,"Extracting",n,t),msg->{line(msg);update(g,msg.startsWith("Get:")?"Downloading packages…":msg.startsWith("Unpacking")?"Unpacking packages…":msg.startsWith("Setting up ")?"Configuring packages…":msg.startsWith("Connecting")||msg.startsWith("Retrying")||msg.startsWith("Download failed")?
                            (msg.startsWith("Download failed")?"Download failed, retrying…":msg):"Setting up Linux",0,0);});
                    s.ready=true;s.save(this);ok=true;return;
                }
                update(g,desktop?"Starting X11":"Opening terminal",0,0);
                if(desktop)g.gpuStart();
                ProcessBuilder pb=g.prepare(!desktop,mode==3,key);g.check();
                if(new File(g.root,"etc/luma/ssh").exists())line("SSH: ssh "+s.user+"@"+address()+" -p 8022");
                if(!desktop){
                    CountDownLatch finished=new CountDownLatch(1);
                    runOnUiThread(()->{
                        if(g.stopped){finished.countDown();return;}
                        try{tty=new Terminal(this,pb,s,mode==3||key!=null?"root":s.user,finished::countDown);}
                        catch(Exception|LinkageError e){line(e.toString());finished.countDown();}
                    });
                    finished.await();ok=tty!=null&&tty.session.getExitStatus()==0;return;
                }
                g.start(pb);
                Thread logger=new Thread(()->{
                    try(BufferedReader in=new BufferedReader(new InputStreamReader(g.child.getErrorStream()))){
                        String msg;while((msg=in.readLine())!=null)line(msg);
                    }catch(IOException ignored){}
                });
                logger.setDaemon(true);logger.start();g.sound(this::line);
                if(mode==4){
                    File display=new File(g.tmp,"rfb");
                    for(int i=0;i<600&&!display.exists()&&g.child.isAlive()&&!g.stopped;i++)Thread.sleep(100);
                    g.check();
                    if(!display.exists()||!g.child.isAlive())throw new IOException("The remote display did not start.");
                    runOnUiThread(()->{
                        if(g.stopped||guest!=g)return;
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        bar.setVisibility(View.GONE);
                        status.setText("Desktop ready   ·   "+Rfb.W+" × "+Rfb.H);
                        detail.setText("The display runs on your computer. Save your work there before ending this session.\n\nClosing the viewer alone does not stop Linux.");
                        page.addView(button("End remote session",true,v->onBackPressed()),-1,-2);
                    });
                    ok=g.child.waitFor()==0;return;
                }
                conn=g.connect();conn.log=this::line;client=conn;line("Local display "+Rfb.W+" × "+Rfb.H);
                g.check();Rfb link=conn;CountDownLatch ready=new CountDownLatch(1);Screen[] views=new Screen[1];
                runOnUiThread(()->{if(!g.stopped)views[0]=new Screen(this,link);ready.countDown();});
                ready.await();g.check();boolean[] first={true};
                link.read((x,y,w,h,p)->{
                    views[0].frame(x,y,w,h,p);
                    if(first[0]){first[0]=false;runOnUiThread(()->{if(!g.stopped)desktop(views[0]);});}
                });
            }catch(Exception e){
                if(e instanceof EOFException&&g.child!=null)try{ok=g.child.waitFor(3,TimeUnit.SECONDS)&&g.child.exitValue()==0;}catch(InterruptedException ignored){}
                if(!ok&&!g.stopped){line(android.util.Log.getStackTraceString(e));
                // Let the session report why it died before it is stopped.
                try{if(g.child!=null&&g.child.waitFor(2,TimeUnit.SECONDS))line("Session exit "+g.child.exitValue());Thread.sleep(300);}catch(InterruptedException ignored){}}}
            finally{
                running=null;Thread.interrupted();if(conn!=null)conn.close();client=null;
                Guest.gpuStop();boolean normal=ok||g.stopped,completed=ok;line("Session ended: ok="+ok+" stoppedByUser="+g.stopped);g.stop();
                try{if(g.child!=null&&!g.child.waitFor(3,TimeUnit.SECONDS))g.child.destroyForcibly();}catch(Exception ignored){}
                runOnUiThread(()->{
                    if(guest!=g||isDestroyed())return;
                    tty=null;guest=null;active=false;
                    stopService(new Intent(this,RunService.class));
                    getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                    getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
                    home();if(!normal||(desktop&&!g.stopped))details();else if(setup&&completed)note("Container ready");
                });
            }
        });
    }
    void immersive(){getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY|View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_LAYOUT_STABLE|View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN|View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);}
    public void onWindowFocusChanged(boolean focus){super.onWindowFocusChanged(focus);if(focus&&client!=null)immersive();}
    void desktop(Screen view){
        FrameLayout f=new FrameLayout(this);center(f,view,-1,-1);
        ImageButton keyboard=new ImageButton(this);keyboard.setBackground(box(0xc0141f37,13));
        keyboard.setImageResource(R.drawable.keyboard);keyboard.setPadding(dp(4),dp(4),dp(4),dp(4));keyboard.setContentDescription("Android keyboard");
        
        FrameLayout.LayoutParams p=new FrameLayout.LayoutParams(dp(43),dp(36),Gravity.RIGHT|Gravity.TOP);
        p.setMargins(0,dp(5),dp(7),0);f.addView(keyboard,p);
        keyboard.setOnClickListener(v->{
            view.requestFocus();InputMethodManager im=getSystemService(InputMethodManager.class);
            if(Build.VERSION.SDK_INT>=30&&f.getRootWindowInsets()!=null&&f.getRootWindowInsets().isVisible(WindowInsets.Type.ime()))
                im.hideSoftInputFromWindow(view.getWindowToken(),0);
            else im.showSoftInput(view,InputMethodManager.SHOW_IMPLICIT);
        });
        HorizontalScrollView tray=new HorizontalScrollView(this);
        tray.setFillViewport(true);tray.setBackground(box(0xeb121c32,15));tray.setVisibility(View.GONE);
        LinearLayout keys=new LinearLayout(this);keys.setGravity(Gravity.CENTER);tray.addView(keys);
        FrameLayout.LayoutParams trayPos=new FrameLayout.LayoutParams(-1,dp(43),Gravity.BOTTOM);
        trayPos.setMargins(dp(6),0,dp(6),dp(4));f.addView(tray,trayPos);
        TextView ctrl=button("Ctrl",false,null),alt=button("Alt",false,null);
        view.ctrl=ctrl;view.alt=alt;
        for(TextView mod:new TextView[]{ctrl,alt}){
            keys.addView(mod,-2,-1);
            mod.setOnClickListener(v->{v.setSelected(!v.isSelected());view.updateModifiers();view.requestFocus();});
        }
        String[] names={"Esc","Tab","←","↑","↓","→","Enter","Win+D","×"};
        int[] codes={0xff1b,0xff09,0xff51,0xff52,0xff54,0xff53,0xff0d,0,0};
        for(int j=0;j<names.length;j++){
            final int idx=j;
            keys.addView(button(names[j],false,v->{
                if(idx==8){tray.setVisibility(View.GONE);view.clearModifiers();}
                else if(idx==7){view.r.key(0xffeb,true);view.r.tap('d');view.r.key(0xffeb,false);}
                else view.typeKey(codes[idx]);
                view.requestFocus();
            }),-2,-1);
        }
        keyboard.setOnLongClickListener(v->{
            boolean open=tray.getVisibility()!=View.VISIBLE;
            tray.setVisibility(open?View.VISIBLE:View.GONE);view.clearModifiers();
            if(open)android.widget.Toast.makeText(this,"Ctrl and Alt apply to the next key",Toast.LENGTH_SHORT).show();
            return true;
        });
        keyboard.setOnTouchListener(new View.OnTouchListener(){
            float downX,downY;boolean moved;
            public boolean onTouch(View v,MotionEvent e){
                if(e.getActionMasked()==MotionEvent.ACTION_DOWN){downX=e.getRawX();downY=e.getRawY();moved=false;}
                if(e.getActionMasked()==MotionEvent.ACTION_MOVE&&Math.abs(e.getRawX()-downX)>dp(28)){
                    moved=true;v.cancelLongPress();v.setPressed(false);
                    p.gravity=Gravity.TOP|(e.getRawX()>downX?Gravity.RIGHT:Gravity.LEFT);v.setLayoutParams(p);
                }
                return moved;
            }
        });
        setContentView(f);view.requestFocus();immersive();
    }
    void end(){
        Guest g=guest;if(g!=null)g.stop();Terminal t=tty;if(t!=null)t.close();
        Rfb r=client;if(r!=null)r.close();
        Thread w=running;if(w!=null&&(g==null||g.child==null))w.interrupt();
    }
    public void onBackPressed(){
        if(!active){if(step<0)super.onBackPressed();else backPage();return;}
        new AlertDialog.Builder(this).setTitle("End session?").setMessage("Save open files before exiting.").setPositiveButton("End",(d,i)->end()).setNegativeButton("Resume",null).setNeutralButton("Log",(d,i)->details()).show();
    }
    public void onDestroy(){end();worker.shutdownNow();stopService(new Intent(this,RunService.class));super.onDestroy();}
}
