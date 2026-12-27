package io.luma.android;


import java.io.*;
import java.util.concurrent.*;
import java.nio.*;

final class Rfb {
    interface Sink { void frame(int x,int y,int w,int h,int[] pixels); }
    static int W=1024,H=640;
    final Closeable socket;
    final DataInputStream in;
    final DataOutputStream out;
    final ExecutorService sender=Executors.newSingleThreadExecutor();
    static final int LINES=48;
    final byte[] raw=new byte[2*W*LINES];
    static final int[] rgb=new int[65536];
    static {for(int i=0;i<65536;i++)rgb[i]=0xff000000|((i>>11)*255/31<<16)|(((i>>5)&63)*255/63<<8)|(i&31)*255/31;}
    final int[] pixels=new int[W*LINES];
    Rfb(Closeable s, InputStream source, OutputStream destination)throws IOException{
        socket=s;in=new DataInputStream(new BufferedInputStream(source,65536));
        out=new DataOutputStream(new BufferedOutputStream(destination));
    }
    volatile boolean ready;
    java.util.function.Consumer<String> log=s->{};
    static String hex(byte[] b){StringBuilder s=new StringBuilder();for(byte x:b)s.append(String.format("%02X ",x&255));return s.toString().trim();}
    String reason()throws IOException{
        int n=in.readInt();if(n<0||n>4096)return "unknown";
        byte[] b=new byte[n];in.readFully(b);return new String(b,"UTF-8");
    }
    void skipString()throws IOException{
        int n=in.readInt();
        if(n<0||n>16777216)throw new IOException("Invalid server data");
        while(n>0){int part=Math.min(raw.length,n);in.readFully(raw,0,part);n-=part;}
    }
    synchronized void request(boolean increment)throws IOException{
        out.writeByte(3);out.writeByte(increment?1:0);out.writeInt(0);
        out.writeShort(W);out.writeShort(H);out.flush();
    }
    void read(Sink sink)throws Exception{
        byte[] server=new byte[12];in.readFully(server);
        log.accept("RFB rx version "+hex(server));
        String banner=new String(server,"US-ASCII");
        if(!banner.matches("RFB \\d{3}\\.\\d{3}\n"))throw new IOException("Not an RFB server: "+hex(server));
        int major=Integer.parseInt(banner.substring(4,7)),minor=Integer.parseInt(banner.substring(8,11));
        if(major<3)throw new IOException("Unsupported RFB "+banner.trim());
        int use=major>3||minor>=8?8:minor==7?7:3;
        byte[] reply=("RFB 003.00"+use+"\n").getBytes("US-ASCII");
        out.write(reply);out.flush();log.accept("RFB tx version "+hex(reply));
        if(use==3){
            int type=in.readInt();log.accept("RFB security (3.3) "+type);
            if(type==0)throw new IOException("Server refused: "+reason());
            if(type!=1)throw new IOException("Unsupported security type "+type);
        }else{
            int n=in.readUnsignedByte();boolean ok=false;
            if(n==0)throw new IOException("Server refused: "+reason());
            for(int i=0;i<n;i++)if(in.readUnsignedByte()==1)ok=true;
            log.accept("RFB security types "+n+", None offered="+ok);
            if(!ok)throw new IOException("Local display refused handshake");
            out.writeByte(1);out.flush();
            if(use==8){
                int result=in.readInt();log.accept("RFB SecurityResult "+result);
                if(result!=0)throw new IOException("Display authentication failed: "+reason());
            }
        }
        out.writeByte(1);out.flush();log.accept("RFB ClientInit sent");
        if(in.readUnsignedShort()!=W||in.readUnsignedShort()!=H)throw new IOException("Unexpected screen size");
        in.readFully(raw,0,16);skipString();log.accept("RFB ServerInit "+W+"x"+H);
        out.write(new byte[]{0,0,0,0,16,16,0,1,0,31,0,63,0,31,11,5,0,0,0,0});
        out.write(new byte[]{2,0,0,1,0,0,0,0});
        request(false);
        // Input may only be sent once the handshake is complete.
        ready=true;log.accept("RFB ready, update requested");
        for(;;){
            int type=in.readUnsignedByte();
            if(type==2)continue;
            if(type==3){in.readFully(raw,0,3);skipString();continue;}
            if(type!=0)throw new IOException("Unexpected display message "+type);
            in.readByte();int count=in.readUnsignedShort();
            for(int i=0;i<count;i++){
                int x=in.readUnsignedShort(),y=in.readUnsignedShort(),w=in.readUnsignedShort(),h=in.readUnsignedShort();
                if(in.readInt()!=0||w+x>W||y+h>H)throw new IOException("Invalid rectangle");
                if(w*h==0)continue;
                // Reuse one bounded buffer for large repaints, even at 1920 x 840.
                for(int dy=0;dy<h;dy+=LINES){
                    int rows=Math.min(LINES,h-dy),len=w*rows;
                    in.readFully(raw,0,len*2);
                    for(int j=0;j<len;j++)pixels[j]=rgb[(raw[2*j]&255)|((raw[2*j+1]&255)<<8)];
                    sink.frame(x,y+dy,w,rows,pixels);
                }
            }
            request(true);
        }
    }
    private interface Task { void write()throws IOException; }
    private void send(Task t){
        if(!ready||sender.isShutdown())return;
        try { sender.execute(()->{
            try{synchronized(this){t.write();out.flush();}}
            catch(IOException e){close();}
        }); } catch (RejectedExecutionException ignored) { /* session closed */ }
    }
    void key(int sym,boolean down){send(()->{out.writeByte(4);out.writeByte(down?1:0);out.writeShort(0);out.writeInt(sym);});}
    void tap(int sym){key(sym,true);key(sym,false);}
    void pointer(int x,int y,int buttons){send(()->{out.writeByte(5);out.writeByte(buttons);out.writeShort(x);out.writeShort(y);});}
    void close(){sender.shutdownNow();try{socket.close();}catch(IOException ignored){}}
}
