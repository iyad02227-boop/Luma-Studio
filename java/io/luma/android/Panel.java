package io.luma.android;
import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.os.*;
import android.text.*;
import android.util.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import io.luma.studio.R;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

abstract class Panel extends Activity {
    static final int bg=0xff101214,card=0xff1c2023,faint=0xff262b2f,fg=0xfff1f4f2,dim=0xffa5aeb3,green=0xffaef3c7,ink=0xff142e21;
    final Map<String,Bitmap> cache=new HashMap<>();
    LinearLayout page,all;
    TextView status,detail; ProgressBar bar;
    Spec edit; int step=-1; String password=""; android.net.Uri imported;
    abstract void run(Spec s,int mode,String pass,android.net.Uri picked,String key);
    abstract void details();
    abstract void report();
    abstract void exportTo(Spec s,android.net.Uri target);
    abstract void importFrom(android.net.Uri source);
    String exportId;
    abstract void end();
    abstract void remove(Spec s);
    abstract void pkg(Spec s,String name,boolean remove);
    abstract void measure(Spec s,TextView result);
    int dp(int i){return Math.round(i*getResources().getDisplayMetrics().density);}
    GradientDrawable box(int c,int n){GradientDrawable g=new GradientDrawable();g.setColor(c);g.setCornerRadius(dp(n));g.setStroke(1,0x30ffffff);return g;}
    LinearLayout layout(boolean col){
        LinearLayout l=new LinearLayout(this);l.setOrientation(col?1:0);l.setGravity(col?Gravity.START:Gravity.CENTER_VERTICAL);return l;
    }
    void pad(View v,int x,int y){v.setPadding(dp(x),dp(y),dp(x),dp(y));}
    TextView label(String t,int size,int color,boolean bold){
        TextView v=new TextView(this);v.setText(t);v.setTextColor(color);v.setTextSize(size);
        v.setTypeface(Typeface.create(bold?"sans-serif-medium":"sans-serif",0));v.setIncludeFontPadding(false);
        v.setGravity(Gravity.CENTER_VERTICAL);v.setLineSpacing(dp(2),1);if(size>=23)v.setLetterSpacing(-.03f);return v;
    }
    void weight(LinearLayout a,View b){a.addView(b,new LinearLayout.LayoutParams(0,-2,1));}
    void space(LinearLayout a,int n){a.addView(new View(this),dp(n),dp(n));}
    void gap(int n){space(page,n);}
    ImageView icon(String key,int size,int color){
        ImageView im=new ImageView(this);
        if(key.equals("luma"))im.setImageResource(R.drawable.mark);
        else{
            if(!cache.containsKey(key))try(InputStream in=getAssets().open("icons/"+key+".png")){cache.put(key,BitmapFactory.decodeStream(in));}catch(Exception ignored){}
            im.setImageBitmap(cache.get(key));
        }
        if(color!=0)im.setColorFilter(color);
        im.setLayoutParams(new LinearLayout.LayoutParams(dp(size),dp(size)));return im;
    }
    void touch(View v,Runnable action){
        v.setOnClickListener(w->action.run());
        v.setForeground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x326cc59a),null,box(Color.WHITE,15)));
    }
    TextView button(String title,boolean main,View.OnClickListener fn){
        TextView v=label(title,15,main?ink:fg,true);v.setGravity(Gravity.CENTER);pad(v,13,11);v.setMinHeight(dp(44));
        v.setBackground(box(main?green:faint,13));if(fn!=null)touch(v,()->fn.onClick(v));return v;
    }
    View glyph(String key,String hint,boolean main,Runnable action){
        ImageView im=icon("i-"+key,44,main?ink:fg);pad(im,11,11);im.setBackground(box(main?green:card,16));im.setContentDescription(hint);touch(im,action);return im;
    }
    void center(FrameLayout f,View v,int w,int h){f.addView(v,new FrameLayout.LayoutParams(w,h,Gravity.CENTER));}
    void note(String t){Toast.makeText(this,t,Toast.LENGTH_LONG).show();}
    void small(String t){TextView v=label(t,14,dim,false);page.addView(v);gap(10);}
    void heading(String t){TextView v=label(t,12,green,true);v.setLetterSpacing(.12f);page.addView(v);gap(10);}
    void title(String t){page.addView(label(t,29,fg,true));gap(10);}
    void screen(String name,Runnable back,View right){
        all=layout(true);all.setBackgroundColor(bg);
        LinearLayout head=layout(false);pad(head,20,12);
        if(back!=null)head.addView(glyph("arrow-left","Back",false,back));else head.addView(icon("luma",35,0));
        space(head,10);weight(head,label(name,18,fg,true));if(right!=null)head.addView(right);all.addView(head,-1,dp(72));
        ScrollView sc=new ScrollView(this);sc.setVerticalScrollBarEnabled(false);
        page=layout(true);pad(page,21,12);
        sc.addView(page,new ScrollView.LayoutParams(-1,-2));all.addView(sc,new LinearLayout.LayoutParams(-1,0,1));
        View focus=getCurrentFocus();
        if(focus instanceof EditText)getSystemService(android.view.inputmethod.InputMethodManager.class).hideSoftInputFromWindow(focus.getWindowToken(),0);
        setContentView(all);page.setAlpha(.3f);page.setTranslationY(dp(7));page.animate().alpha(1).translationY(0).setDuration(160).start();
    }
    void footer(String t,Runnable action){LinearLayout row=layout(false);pad(row,20,14);row.addView(button(t,true,v->action.run()),-1,dp(51));all.addView(row,-1,-2);}
    LinearLayout tile(String logo,String top,String bottom,boolean selected,Runnable action){
        LinearLayout l=layout(false);pad(l,14,14);
        GradientDrawable d=box(selected?0xff193329:card,16);if(selected)d.setStroke(dp(1),0xff578970);l.setBackground(d);
        if(logo!=null){l.addView(icon(logo,logo.startsWith("i-")?23:32,logo.startsWith("i-")?selected?green:dim:0));space(l,14);}
        LinearLayout c=layout(true);c.addView(label(top,16,fg,true));
        if(bottom!=null){space(c,4);c.addView(label(bottom,13,selected?green:dim,false));}weight(l,c);
        if(action!=null){space(l,6);l.addView(icon(selected?"i-check":"i-chevron-right",18,selected?green:dim));touch(l,action);}
        page.addView(l,-1,-2);gap(8);return l;
    }
    void home(){
        setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
        step=-1;edit=null;password="";imported=null;
        screen("Luma Studio",null,glyph("plus","New container",true,()->{edit=new Spec();wizard(0);}));
        List<Spec> list=Spec.all(this);gap(10);
        title("Containers");small(Spec.ABI+"   ·   "+Spec.size(getNoBackupFilesDir().getUsableSpace()>>20)+" available on this device");
        gap(8);
        if(list.isEmpty()){
            LinearLayout hero=layout(true);hero.setBackground(box(card,22));pad(hero,18,20);
            LinearLayout marks=layout(false);
            for(String key:new String[]{"debian","ubuntu","arch"}){marks.addView(icon(key,38,0));space(marks,14);}
            hero.addView(marks);space(hero,32);hero.addView(label("Your first Linux system",21,fg,true));space(hero,8);
            hero.addView(label("Tap + to choose a distribution. Start with a shell or install a desktop.",15,dim,false));space(hero,12);
            page.addView(hero,-1,-2);gap(20);
            tile("i-folder","Use a local archive","Luma v1.0 from your computer",false,()->{
                Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
                startActivityForResult(i,41);
            });
        }
        for(Spec s:list){
            LinearLayout pane=layout(true);pane.setBackground(box(card,20));pad(pane,15,15);
            LinearLayout h=layout(false);h.addView(icon(Spec.logos[s.os],39,0));space(h,12);LinearLayout col=layout(true);
            col.addView(label(s.name,19,fg,true));space(col,4);col.addView(label(Spec.distro[s.os]+"  ·  "+s.user,13,dim,false));weight(h,col);
            h.addView(glyph("settings","Settings",false,()->settings(s)));pane.addView(h,-1,-2);space(pane,14);
            TextView info=label(s.ready?Spec.desktop[s.gui]+"    /    "+"Local":"Setup incomplete",13,s.ready?green:0xffffc285,true);
            pane.addView(info);space(pane,12);
            LinearLayout actions=layout(false);
            if(!s.ready)weight(actions,button("Resume setup",true,v->{edit=s;wizard(2);}));
            else{
                weight(actions,button("Terminal",s.gui==0,v->run(s,1,"",null,null)));
                if(s.gui!=0){space(actions,8);weight(actions,button("Desktop",true,v->run(s,2,"",null,null)));}
            }
            pane.addView(actions,-1,-2);page.addView(pane,-1,-2);gap(12);
        }
        gap(14);tile("i-folder","App Store","Install apps into a container",true,()->store(target,false,""));
        tile("i-hard-drive","Library","Installed apps and their size",false,()->pickContainer(true));
        tile("i-folder","Import container","Restore a .tar.gz backup",false,()->startActivityForResult(
            new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE),43));
        tile("i-terminal","Session log","Diagnostics and touch controls",false,this::details);
        tile("i-package","Report a problem","Open a GitHub issue with the log attached",false,this::report);
        tile("i-folder","Phone files","Show phone storage inside Linux at /phone",false,()->requestPermissions(new String[]{android.Manifest.permission.READ_EXTERNAL_STORAGE,android.Manifest.permission.WRITE_EXTERNAL_STORAGE},7));
        tile("i-folder","Check for updates","Get the newest version from GitHub",false,()->Updater.check(this,true));
        nav(0);
    }
    protected void onActivityResult(int req,int result,Intent data){
        super.onActivityResult(req,result,data);
        if(result==RESULT_OK&&data!=null&&data.getData()!=null){
            if(req==43)importFrom(data.getData());
            if(req==42)for(Spec s:Spec.all(this))if(s.id.equals(exportId))exportTo(s,data.getData());
        }
        if(req==41&&result==RESULT_OK&&data!=null&&data.getData()!=null){
            imported=data.getData();edit=new Spec();edit.os=3;edit.sound=false;wizard(1);
        }
    }
    EditText field(String title,String value,boolean secure){
        TextView cap=label(title,13,dim,true);page.addView(cap);gap(6);
        EditText f=new EditText(this);f.setSingleLine(true);f.setTextSize(16);f.setBackground(box(card,13));pad(f,14,12);f.setTextColor(fg);f.setHintTextColor(dim);
        if(secure)f.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        f.setInputType(InputType.TYPE_CLASS_TEXT|(secure?InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS));
        f.setText(value);f.setSaveEnabled(false);page.addView(f,-1,dp(48));gap(15);return f;
    }
    void backPage(){
        if(step==0||step==8||step==6||step==7||step==1&&imported!=null||step==2&&edit!=null&&edit.dir(this).exists())home();
        else if(step==5)settings(edit);else if(step>0)wizard(step-1);else home();
    }
    void wizard(int n){
        step=n;Spec s=edit;
        screen(n==5?"Desktop and sound":"New container",this::backPage,null);
        if(n==5){desktops(s,n);footer("Apply changes",()->run(s,0,"",null,null));return;}
        LinearLayout line=layout(false);
        for(int i=0;i<5;i++){View b=new View(this);b.setBackground(box(i<=n?green:faint,2));line.addView(b,new LinearLayout.LayoutParams(0,dp(3),1));space(line,5);}
        page.addView(line,-1,-2);gap(24);heading("0"+(n+1)+"   /   05");
        if(n==0){
            title("Choose Linux");small("Select a 64-bit ARM image. Each container keeps its own files.");
            for(int i=0;i<3;i++){final int k=i;tile(Spec.logos[i],Spec.distro[i],Spec.release[i]+"   ·   "+Spec.size(Spec.bytes[i]>>20),s.os==i,()->{s.os=k;s.mask=0;wizard(0);});}
            gap(8);small(s.os==2?"Arch Linux ARM ships a full system image. The pinned download may expire when the mirror updates.":"Base image only. Desktop and app downloads are calculated later.");
        }else if(n==1||n==5){
            desktops(s,n);
        }else if(n==2){
            title("Set up your account");
            boolean locked=s.dir(this).exists();
            EditText name=field("Container name",s.name.isEmpty()?Spec.distro[s.os]+" "+(1+Spec.all(this).size()):s.name,false);
            EditText user=field("Linux username",s.user,false);user.setEnabled(!locked);
            EditText pw=field(locked?"Password if the account was not created":"Linux password",password,true);
            small("Use 8 or more characters. This password is for Linux, not an app lock. Linux sessions sign in automatically.");
            footer("Choose applications",()->{
                String u=user.getText().toString(),v=name.getText().toString().trim(),pass=pw.getText().toString();
                if(v.isEmpty()||v.length()>32){note("Use a name of 1–32 characters.");return;}
                if(!Spec.validUser(u)){note("Use a new username with lowercase letters, numbers, _ or -.");return;}
                if(pass.length()<8||pass.contains("\n")||pass.contains(":")||pass.contains("\r")){note("Use 8+ characters without colons or line breaks.");return;}
                password=pass;s.name=v;s.user=u;wizard(3);
            });return;
        }else if(n==3){
            title("Applications");small("Optional packages. Graphical apps require a desktop.");
            tile("i-package","Minimal","No extra applications",s.mask==0,()->{s.mask=0;wizard(3);});
            for(int i=0;i<Spec.apps.length;i++){
                int k=i;boolean ok=s.allowed(i)&&(s.gui!=0||i==4||i==5);
                LinearLayout item=tile(Spec.icons[i],Spec.apps[i],ok?"~"+Spec.mb[i]+" MiB":!s.allowed(i)?"Unavailable on this image":"Desktop required",s.has(i),ok?()->{int y=((ScrollView)page.getParent()).getScrollY();s.mask^=1<<k;wizard(3);restorePosition(y);}:null);
                if(!ok)item.setAlpha(.5f);
            }
            gap(10);small("Chrome and VS Code use vendor packages. Some builds need browser sandbox features unavailable under PRoot.");
        }else{
            title(s.name);small(s.user+"   /   "+Spec.distro[s.os]+"   /   "+Spec.desktop[s.gui]);
            tile("i-download","Estimated transfer","~"+Spec.size(s.estimate(false)-(imported==null?0:Spec.bytes[3]>>20))+" including packages",false,null);
            tile("i-hard-drive","After installation","~"+Spec.size(s.estimate(true))+" plus caches",false,null);
            small("Base archive "+Spec.bytes[s.os]+" bytes. Repository updates can change the final size.");
            for(int i=0;i<Spec.apps.length;i++)if(s.has(i))small("+  "+Spec.apps[i]);
            small("Keep this screen open during setup. A container uses PRoot and shares Android’s app sandbox.");
            footer("Create container",()->{if(s.estimate(true)>s.storage*1024L)s.storage=(int)(s.estimate(true)/1024)+2;run(s,0,password,imported,null);});return;
        }
        footer("Continue",()->wizard(n+1));
    }
    void desktops(Spec s,int n){
        title("Desktop");small("Start with a shell and add a desktop at any time.");
        String[] icons={"i-terminal","luma","i-monitor","i-grid-2x2","i-layers","i-monitor"};
        String[] desc={"Minimal • no display server","Recommended   ·   Designed for Luma","Xfce desktop and Thunar","Lightweight • Openbox","Unavailable • requires a systemd session","Full desktop • heavy, needs 6 GB RAM or more"};
        for(int i=0;i<=5;i++){
            if(i==5&&s.os==2)continue;
            int k=i;LinearLayout l=tile(icons[i],Spec.desktop[i],desc[i],s.gui==i,i!=4?()->{s.gui=k;if(k==0)s.mask&=48;wizard(n);}:null);
            if(i==4)l.setAlpha(.45f);
        }
        if(s.gui!=0)tile("i-volume-2","PulseAudio",s.sound?"Enabled":"Off",s.sound,()->{s.sound=!s.sound;wizard(n);});
        if(n==5)small("Switching the session does not uninstall previous packages.");
    }
    void restorePosition(int y){
        LinearLayout target=page;
        target.post(()->{if(target.getParent() instanceof ScrollView)((ScrollView)target.getParent()).scrollTo(0,y);});
    }
    void settings(Spec s){
        int oldY=step==6?((ScrollView)page.getParent()).getScrollY():0;
        step=6;edit=s;screen("Container",this::home,null);restorePosition(oldY);
        EditText name=field("Name",s.name,false);
        name.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence t,int a,int b,int c){}
            public void onTextChanged(CharSequence t,int a,int b,int c){}
            public void afterTextChanged(android.text.Editable e){
                String v=e.toString().trim();if(!v.isEmpty()&&v.length()<=32)s.name=v;
            }
        });
        if(s.ready){
            tile("i-monitor",Spec.desktop[s.gui],"Change desktop or sound",false,()->wizard(5));
            java.io.File ssh=new java.io.File(new Guest(this,s).root,"etc/luma/ssh");
            tile("i-terminal","SSH server",ssh.exists()?"On  •  ssh "+s.user+"@"+address()+" -p 8022":"Off  •  tap to turn on",ssh.exists(),()->{
                if(ssh.exists()){ssh.delete();settings(s);return;}
                new android.app.AlertDialog.Builder(this).setTitle("Turn on SSH").setMessage("Anyone on the same network who knows your Linux password can sign in while a session is running. Use a strong password.")
                    .setPositiveButton("Turn on",(d,w)->{ssh.getParentFile().mkdirs();try{ssh.createNewFile();run(s,0,"",null,null);}catch(java.io.IOException ignored){}}).setNegativeButton("Cancel",null).show();
            });
            java.io.File gpu=new java.io.File(new Guest(this,s).root,"etc/luma/gpu");
            if(Spec.ABI.equals("arm64-v8a")||Spec.ABI.equals("x86_64"))tile("i-cpu","GPU acceleration",gpu.exists()?"On (VirGL, experimental)  •  "+android.os.Build.MODEL:"Off  •  tap to turn on",gpu.exists(),()->{
                if(gpu.exists()){gpu.delete();settings(s);return;}
                gpu.getParentFile().mkdirs();try{gpu.createNewFile();run(s,0,"",null,null);}catch(java.io.IOException ignored){}
            });
            tile("i-hard-drive","Repair container","Fix broken packages and interrupted setup",false,()->run(s,0,"",null,null));
            tile("i-terminal","Maintenance shell","Administrator inside Debian, Ubuntu or Arch",false,()->run(s,3,"",null,null));
        }
        String[] profiles={"Economy • 576p","Balanced • 680p","Detail • 840p"};
        tile("i-monitor-play","Screen resolution",profiles[s.res],false,()->{s.res=(s.res+1)%3;settings(s);});
        tile("i-cpu","Process memory",s.ram==0?"No limit":sizeName(s.ram),false,()->packSize("Process memory",new int[]{0,512,1024,2048,4096,8192,16384,32768},s.ram,v->{s.ram=v;settings(s);}));
        tile("i-hard-drive","Storage warning",s.storage+" GB",false,()->packSize("Storage warning",new int[]{1024,2048,4096,8192,16384,32768},s.storage*1024,v->{s.storage=v/1024;settings(s);}));
        TextView used=button("Check storage usage",false,v->{TextView t=(TextView)v;t.setText("Counting files…");measure(s,t);});page.addView(used,-1,-2);gap(8);
        small("Tap above to compare file sizes with the warning level. Storage grows as needed. The warning is not a quota. The memory limit applies per process and may prevent large apps from starting.");
        if(s.ready){page.addView(button("Export container",false,v->{exportId=s.id;startActivityForResult(
            new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/gzip").addCategory(Intent.CATEGORY_OPENABLE)
            .putExtra(Intent.EXTRA_TITLE,s.name.replaceAll("[^A-Za-z0-9._-]","_")+".tar.gz"),42);}),-1,-2);gap(8);}
        TextView del=button("Delete container",false,v->new AlertDialog.Builder(this).setTitle("Delete "+s.name+"?").setMessage("All files in this container will be permanently removed.").setNegativeButton("Keep",null).setPositiveButton("Delete",(dialog,i)->remove(s)).show());
        del.setTextColor(0xffffb1a2);page.addView(del,-1,-2);
        footer("Save changes",()->{String val=name.getText().toString().trim();if(val.isEmpty()||val.length()>32){note("Use 1–32 characters.");return;}s.name=val;s.save(this);home();});
    }
    static final String CATALOG="Editors|VS Code:code:vscode,Antigravity:antigravity:com.google.Antigravity,OpenCode:opencode:opencode,Geany:geany:org.geany.Geany,Neovim:neovim:neovim,Vim:vim:vim,Emacs:emacs:emacs,Kate:kate:org.kde.kate,Mousepad:mousepad:org.xfce.mousepad,gedit:gedit:org.gnome.gedit,Meld:meld:org.gnome.meld\nInternet|Google Chrome:google-chrome-stable:google-chrome,Brave:brave-browser:brave,Firefox ESR:firefox-esr:firefox,Chromium:chromium:chromium,Epiphany:epiphany-browser:org.gnome.Epiphany,Falkon:falkon:org.kde.falkon,Thunderbird:thunderbird:thunderbird,qBittorrent:qbittorrent:qbittorrent,Transmission:transmission-gtk:transmission,FileZilla:filezilla:filezilla,Remmina:remmina:remmina,HexChat:hexchat:io.github.Hexchat,Pidgin:pidgin:im.pidgin.Pidgin3\nMedia|VLC:vlc:vlc,mpv:mpv:mpv,OBS Studio:obs-studio:obs-studio,Audacity:audacity:org.audacityteam.Audacity,Kdenlive:kdenlive:org.kde.kdenlive,Shotcut:shotcut:org.shotcut.Shotcut,HandBrake:handbrake:fr.handbrake.ghb,FFmpeg:ffmpeg:ffmpeg\nGraphics|GIMP:gimp:gimp,Inkscape:inkscape:inkscape,Krita:krita:krita,Blender:blender:blender,Darktable:darktable:org.darktable.Darktable,RawTherapee:rawtherapee:com.rawtherapee.RawTherapee,MyPaint:mypaint:org.mypaint.MyPaint,Scribus:scribus:net.scribus.Scribus,FreeCAD:freecad:org.freecad.FreeCAD,KiCad:kicad:org.kicad.KiCad,OpenSCAD:openscad:org.openscad.OpenSCAD,ImageMagick:imagemagick:imagemagick\nOffice|LibreOffice:libreoffice:libreoffice,Writer:libreoffice-writer:libreoffice-writer,Evince:evince:org.gnome.Evince,Okular:okular:org.kde.okular,Zathura:zathura:org.pwmt.zathura,Xournal++:xournalpp:com.github.xournalpp.xournalpp,Calibre:calibre:calibre,KeePassXC:keepassxc:keepassxc,Stellarium:stellarium:org.stellarium.Stellarium\nDevelopment|Git:git:git,Python:python3:python,pip:python3-pip:pypi,Node.js:nodejs:nodejs,npm:npm:npm,Java JDK:default-jdk:java,GCC tools:build-essential:gcc,CMake:cmake:cmake,Go:golang:go,Rust:rustc:rust,PHP:php-cli:php,Ruby:ruby:ruby,SQLite:sqlite3:sqlite,MariaDB:mariadb-server:mariadb,PostgreSQL:postgresql:postgresql,Redis:redis-server:redis,nginx:nginx:nginx,Apache:apache2:apache,Jupyter:jupyter-notebook:jupyter,IDLE:idle3:python,Octave:octave:org.octave.Octave,R:r-base:r\nGames|SuperTux:supertux:org.supertuxproject.SuperTux,SuperTuxKart:supertuxkart:net.supertuxkart.SuperTuxKart,0 A.D.:0ad:com.play0ad.zeroad,Minetest:minetest:net.minetest.Minetest,Chess:gnome-chess:org.gnome.Chess\nTools|htop:htop:htop,curl:curl:curl,wget:wget:wget,GParted:gparted:gparted,File Roller:file-roller:org.gnome.FileRoller,7-Zip:p7zip-full:7zip,tmux:tmux:tmux,Zsh:zsh:zsh,fish:fish:fish,OpenSSH client:openssh-client:openssh,Nmap:nmap:nmap,Ranger:ranger:ranger,MC:mc:mc,ncdu:ncdu:ncdu,rsync:rsync:rsync,unzip:unzip:unzip,jq:jq:jq,ripgrep:ripgrep:ripgrep,fzf:fzf:fzf";
    Spec target;
    static List<String[]> apps(){
        List<String[]> list=new java.util.ArrayList<>();
        for(String line:CATALOG.split("\n")){String[] c=line.split("\\|");
            for(String a:c[1].split(",")){String[] p=a.split(":");list.add(new String[]{p[0],p[1],p[2],c[0]});}}
        return list;
    }
    List<Spec> containers(){
        List<Spec> list=new java.util.ArrayList<>();
        for(Spec s:Spec.all(this))if(s.ready&&s.os!=2)list.add(s);
        return list;
    }
    void pickContainer(boolean library){
        List<Spec> list=containers();
        if(!library){store(target,false,"");return;}
        if(list.isEmpty()){note("Create a Debian or Ubuntu container first.");return;}
        String[] names=new String[list.size()];for(int i=0;i<names.length;i++)names[i]=list.get(i).name;
        new android.app.AlertDialog.Builder(this).setTitle("Choose a container").setItems(names,(x,i)->store(list.get(i),true,"")).show();
    }
    View art(String[] app,int size){
        String key="store/"+app[2];
        if(!cache.containsKey(key))try(InputStream in=getAssets().open("icons/"+key+".png")){cache.put(key,BitmapFactory.decodeStream(in));}catch(Exception ignored){cache.put(key,null);}
        Bitmap b=cache.get(key);View v;
        if(b!=null){ImageView im=new ImageView(this);im.setImageBitmap(b);pad(im,size/8,size/8);v=im;v.setBackground(box(card,size/4));}
        else{TextView t=label(app[0].substring(0,1).toUpperCase(),size/2,Color.WHITE,true);t.setGravity(Gravity.CENTER);v=t;
            v.setBackground(box(Color.HSVToColor(new float[]{(app[0].hashCode()&0x7fffffff)%360,.55f,.6f}),size/4));}
        v.setLayoutParams(new LinearLayout.LayoutParams(dp(size),dp(size)));return v;
    }
    View cell(String[] app,Map<String,Long> have,boolean library){
        LinearLayout c=layout(true);c.setGravity(Gravity.CENTER_HORIZONTAL);pad(c,6,6);
        c.addView(art(app,68));space(c,8);
        TextView n=label(app[0],13,fg,false);n.setMaxLines(1);n.setEllipsize(TextUtils.TruncateAt.END);n.setGravity(Gravity.CENTER);c.addView(n,-1,-2);space(c,3);
        TextView sub=label(have.containsKey(app[1])?"Installed":app[3],11,have.containsKey(app[1])?green:dim,false);sub.setGravity(Gravity.CENTER);c.addView(sub,-1,-2);
        touch(c,()->app(app,library));return c;
    }
    void store(Spec s,boolean library,String query){
        List<Spec> list=containers();
        if(s==null&&!list.isEmpty())s=list.get(0);
        target=s;step=8;screen(library?"Library":"App Store",this::home,null);
        Map<String,Long> have=s==null?new java.util.HashMap<>():installed(s);
        EditText find=new EditText(this);find.setSingleLine(true);find.setHint("Search apps");find.setText(query);find.setTextColor(fg);find.setHintTextColor(dim);
        find.setTextSize(16);find.setBackground(box(card,26));pad(find,20,13);page.addView(find,-1,dp(52));gap(10);
        HorizontalScrollView chips=new HorizontalScrollView(this);chips.setHorizontalScrollBarEnabled(false);LinearLayout row=layout(false);chips.addView(row);page.addView(chips,-1,-2);gap(14);
        LinearLayout body=layout(true);page.addView(body,-1,-2);
        String[] picked={"For you"};List<TextView> tabs=new java.util.ArrayList<>();
        Runnable fill=()->{
            body.removeAllViews();
            for(TextView t:tabs){boolean on=t.getText().toString().equals(picked[0]);t.setTextColor(on?ink:fg);t.setBackground(box(on?green:card,18));}
            String q=find.getText().toString().trim().toLowerCase(java.util.Locale.ROOT);
            List<String[]> show=new java.util.ArrayList<>();
            for(String[] a:apps())if((!library||have.containsKey(a[1]))&&(a[0]+" "+a[1]+" "+a[3]).toLowerCase(java.util.Locale.ROOT).contains(q)
                &&(picked[0].equals("For you")||picked[0].equals(a[3])))show.add(a);
            if(show.isEmpty()){body.addView(label(library?"No installed apps yet.":"No apps match your search.",14,dim,false));return;}
            if(!library&&q.isEmpty()&&picked[0].equals("For you")){
                for(String line:CATALOG.split("\n")){String name=line.split("\\|")[0];
                    body.addView(label(name,18,fg,true));space(body,10);
                    HorizontalScrollView h=new HorizontalScrollView(this);h.setHorizontalScrollBarEnabled(false);LinearLayout r=layout(false);h.addView(r);
                    for(String[] a:show)if(a[3].equals(name))r.addView(cell(a,have,false),dp(96),-2);
                    body.addView(h,-1,-2);space(body,20);}
            }else{
                int cols=Math.max(3,getResources().getDisplayMetrics().widthPixels/dp(112));LinearLayout r=null;
                for(int i=0;i<show.size();i++){
                    if(i%cols==0){r=layout(false);r.setGravity(Gravity.TOP);body.addView(r,-1,-2);space(body,10);}
                    r.addView(cell(show.get(i),have,library),new LinearLayout.LayoutParams(0,-2,1));}
                for(int i=show.size()%cols;i>0&&i<cols;i++)r.addView(new View(this),new LinearLayout.LayoutParams(0,1,1));
            }
        };
        List<String> names=new java.util.ArrayList<>();names.add("For you");for(String line:CATALOG.split("\n"))names.add(line.split("\\|")[0]);
        for(String name:names){TextView t=label(name,13,fg,true);pad(t,16,9);t.setOnClickListener(v->{picked[0]=name;fill.run();});tabs.add(t);row.addView(t);space(row,8);}
        find.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence a,int b,int c,int d){}
            public void onTextChanged(CharSequence a,int b,int c,int d){fill.run();}
            public void afterTextChanged(Editable e){}
        });
        fill.run();nav(library?2:1);
    }
    void app(String[] a,boolean library){
        Spec s=target;String title=a[0],id=a[1];
        boolean got=s!=null&&installed(s).containsKey(id);
        step=8;screen(title,()->store(s,library,""),null);gap(10);
        LinearLayout h=layout(false);h.addView(art(a,96));space(h,18);LinearLayout col=layout(true);
        col.addView(label(title,23,fg,true));space(col,6);col.addView(label(a[3]+"  ·  "+id,13,green,false));weight(h,col);page.addView(h,-1,-2);gap(20);
        page.addView(button(got?"Uninstall":"Install",!got,v->{
            List<Spec> list=containers();
            if(list.isEmpty()){note("Create a Debian or Ubuntu container to install apps.");return;}
            if(got){pkg(s,id,true);return;}
            String[] names=new String[list.size()];for(int i=0;i<names.length;i++)names[i]=list.get(i).name;
            new android.app.AlertDialog.Builder(this).setTitle("Install "+title+" in").setItems(names,(x,i)->pkg(list.get(i),id,false)).show();
        }),-1,-2);gap(10);
        if(got&&s.gui!=0){page.addView(button("Open",true,v->{
            String cmd=id.equals("code")||id.equals("google-chrome-stable")||id.equals("brave-browser")||id.equals("chromium")||id.equals("antigravity")?id+" --no-sandbox":id.equals("libreoffice-writer")?"libreoffice --writer":id;
            try{java.nio.file.Files.write(new java.io.File(s.dir(this),"linux/etc/luma/open").toPath(),cmd.getBytes());run(s,2,"",null,null);}catch(Exception e){note("Cannot open "+title);}
        }),-1,-2);gap(10);}
        small(s==null?"You need a Debian or Ubuntu container before installing.":"Container: "+s.name);
        nav(library?2:1);
    }
    java.util.Map<String,Long> installed(Spec s){
        java.util.Map<String,Long> m=new java.util.HashMap<>();
        try(java.io.BufferedReader r=new java.io.BufferedReader(new java.io.FileReader(new java.io.File(s.dir(this),"linux/var/lib/dpkg/status")))){
            String line,name="";boolean ok=false;
            while((line=r.readLine())!=null){
                if(line.startsWith("Package: ")){name=line.substring(9);ok=false;}
                else if(line.startsWith("Status: "))ok=line.endsWith(" ok installed");
                else if(ok&&line.startsWith("Installed-Size: "))m.put(name,Long.parseLong(line.substring(16).trim()));
            }
        }catch(Exception e){note("Cannot read installed packages");}
        if(java.nio.file.Files.exists(new java.io.File(s.dir(this),"linux/usr/local/bin/opencode").toPath(),java.nio.file.LinkOption.NOFOLLOW_LINKS))m.put("opencode",0L);
        return m;
    }
    void nav(int selected){
        LinearLayout bar=layout(false);bar.setBackground(box(0xb0253352,28));pad(bar,8,8);bar.setGravity(Gravity.CENTER);
        String[] names={"Home","Store","Library","Log"},marks={"⌂","⌕","♡","≡"};
        for(int i=0;i<4;i++){int n=i;boolean on=i==selected;
            TextView t=label(on?marks[i]+"  "+names[i]:marks[i],on?15:20,fg,true);t.setGravity(Gravity.CENTER);pad(t,16,9);
            if(on){t.setBackground(box(0xffe0533d,22));t.setScaleX(.6f);t.animate().scaleX(1).setDuration(260);}
            t.setContentDescription(names[i]);t.setOnClickListener(v->{if(n==0)home();else if(n==3)details();else pickContainer(n==2);});
            bar.addView(t,new LinearLayout.LayoutParams(0,-2,on?2:1));}
        LinearLayout wrap=layout(true);pad(wrap,16,10);wrap.addView(bar,-1,-2);all.addView(wrap,-1,-2);
        page.setAlpha(0);page.setTranslationY(dp(10));page.animate().alpha(1).translationY(0).setDuration(240);
    }
    static String sizeName(int mb){return mb==0?"None":mb<1024?mb+" MB":mb/1024+" GB";}
    void packSize(String title,int[] values,int current,java.util.function.IntConsumer pick){
        LinearLayout grid=layout(true);pad(grid,16,16);
        android.app.AlertDialog dialog=new android.app.AlertDialog.Builder(this).setTitle(title).setView(grid).create();
        LinearLayout row=null;
        for(int i=0;i<values.length;i++){
            if(i%4==0){row=layout(false);grid.addView(row,-1,-2);space(grid,8);}
            int value=values[i];
            TextView b=button(sizeName(value),value==current,v->{dialog.dismiss();pick.accept(value);});
            b.setTextSize(13);b.setPadding(0,dp(12),0,dp(12));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(dp(3),0,dp(3),0);row.addView(b,lp);
        }
        dialog.show();
        dialog.getWindow().getDecorView().setAlpha(0);dialog.getWindow().getDecorView().animate().alpha(1).setDuration(220);
    }
    void progress(Spec s){
        step=7;screen("Session",this::onBackPressed,null);gap(20);page.addView(icon(Spec.logos[s.os],56,0));gap(22);title(s.name);
        status=label("Checking storage…",17,green,true);page.addView(status);gap(12);
        bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);bar.setProgressTintList(android.content.res.ColorStateList.valueOf(green));bar.setIndeterminate(true);page.addView(bar,-1,dp(15));gap(20);
        detail=label("",12,dim,false);detail.setTypeface(Typeface.MONOSPACE);page.addView(detail,-1,-2);gap(18);footer("Session log",this::details);
    }
    @Override protected void onStart(){super.onStart();if(step<0)Updater.check(this,false);}
    @Override public void onTrimMemory(int level){super.onTrimMemory(level);if(level>=android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW)cache.clear();}
    @Override protected void onPostCreate(android.os.Bundle state){
        super.onPostCreate(state);
        android.content.SharedPreferences p=getSharedPreferences("keepalive",MODE_PRIVATE);
        if(p.getBoolean("asked",false))return;
        new android.app.AlertDialog.Builder(this).setTitle("Keep Linux running")
            .setMessage("Allow Luma Studio to ignore battery optimisation. On Android 12 or newer, if Linux stops with signal 9, open Developer options and turn on \"Disable child process restrictions\".")
            .setPositiveButton("Allow",(d,w)->{try{startActivity(new android.content.Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,android.net.Uri.parse("package:"+getPackageName())));}catch(Exception ignored){}})
            .setNegativeButton("Later",null).show();
        p.edit().putBoolean("asked",true).apply();
    }
    static String address(){
        try{
            for(java.net.NetworkInterface n:java.util.Collections.list(java.net.NetworkInterface.getNetworkInterfaces()))
                for(java.net.InetAddress a:java.util.Collections.list(n.getInetAddresses()))
                    if(a instanceof java.net.Inet4Address&&a.isSiteLocalAddress())return a.getHostAddress();
        }catch(java.net.SocketException ignored){}
        return "PHONE-IP";
    }
}
