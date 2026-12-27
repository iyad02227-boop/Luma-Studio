package io.luma.android;
import java.net.*;
import java.nio.channels.*;
import java.io.*;
import java.util.concurrent.*;
/** Test with a 1024x640 TigerVNC server on a test-only Unix socket. */
public class DisplayCheck {
    public static void main(String[] args)throws Exception{
        SocketChannel ch=SocketChannel.open(UnixDomainSocketAddress.of(args[0]));
        Rfb c=new Rfb(ch,Channels.newInputStream(ch),Channels.newOutputStream(ch));
        int[] count={0};
        try{
            c.read((x,y,w,h,px)->{
                count[0]+=w*h;
                if(count[0]>=1024*640){
                    System.out.printf("First frame received (%d pixels, last sample %08x)%n",count[0],px[w*h-1]);
                    c.pointer(125,121,1);c.pointer(125,121,0);
                    c.tap('k');c.key(0xffe3,true);c.tap('c');c.key(0xffe3,false);
                    c.sender.shutdown();
                    try{if(!c.sender.awaitTermination(2,TimeUnit.SECONDS))throw new AssertionError();}
                    catch(InterruptedException e){throw new AssertionError(e);}
                    throw new Done();
                }
            });
        }catch(Done success){System.out.println("Input sent");}
        finally{c.close();}
    }
    static class Done extends RuntimeException{}
}
