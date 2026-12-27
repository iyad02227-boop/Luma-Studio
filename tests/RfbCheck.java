package io.luma.android;
import java.io.*;
import java.net.*;
import java.util.*;
/** Handshake test: fragmented server bytes, RFB 3.3/3.7/3.8, early input. */
public class RfbCheck {
    static class Done extends RuntimeException{}
    static void slow(OutputStream o,byte[] b)throws Exception{for(byte x:b){o.write(x);o.flush();Thread.sleep(1);}}
    static byte[] read(DataInputStream i,int n)throws IOException{byte[] b=new byte[n];i.readFully(b);return b;}
    static void expect(boolean ok,String what){if(!ok)throw new AssertionError(what);}
    public static void main(String[] args)throws Exception{
        Rfb.W=4;Rfb.H=2;
        for(int minor:new int[]{3,7,8}){
            ServerSocket listen=new ServerSocket(0);Throwable[] fail={null};
            String version="RFB 003.00"+minor+"\n";
            Thread server=new Thread(()->{try(Socket s=listen.accept()){
                DataInputStream i=new DataInputStream(s.getInputStream());OutputStream o=s.getOutputStream();
                Thread.sleep(100);slow(o,version.getBytes("US-ASCII"));
                expect(new String(read(i,12),"US-ASCII").equals(version),"version reply");
                if(minor==3)slow(o,new byte[]{0,0,0,1});
                else{slow(o,new byte[]{1,1});expect(i.read()==1,"security choice");if(minor==8)slow(o,new byte[4]);}
                expect(i.read()==1,"ClientInit");
                ByteArrayOutputStream init=new ByteArrayOutputStream();DataOutputStream d=new DataOutputStream(init);
                d.writeShort(4);d.writeShort(2);d.write(new byte[16]);d.writeInt(1);d.write('x');slow(o,init.toByteArray());
                expect(read(i,20)[0]==0,"SetPixelFormat");expect(read(i,8)[0]==2,"SetEncodings");expect(read(i,10)[0]==3,"request");
                ByteArrayOutputStream up=new ByteArrayOutputStream();d=new DataOutputStream(up);
                d.write(0);d.write(0);d.writeShort(1);d.writeShort(0);d.writeShort(0);d.writeShort(4);d.writeShort(2);d.writeInt(0);d.write(new byte[16]);
                slow(o,up.toByteArray());i.read();
            }catch(Throwable t){fail[0]=t;}});
            server.start();
            Socket s=new Socket("127.0.0.1",listen.getLocalPort());
            Rfb c=new Rfb(s,s.getInputStream(),s.getOutputStream());
            c.pointer(1,1,0);Thread.sleep(50);
            boolean[] framed={false};
            try{c.read((x,y,w,h,p)->{framed[0]=true;throw new Done();});}catch(Done ok){}finally{c.close();}
            server.join(5000);listen.close();
            if(fail[0]!=null)throw new AssertionError("3."+minor,fail[0]);
            expect(framed[0],"no frame");System.out.println("PASS RFB 3."+minor);
        }
    }
}
