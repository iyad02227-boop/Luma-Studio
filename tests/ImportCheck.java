package io.luma.android;
import java.io.*;
public class ImportCheck {
    public static void main(String[] args)throws Exception{
        File temp=new File(args[1]);
        if(!temp.mkdir())throw new IOException("Choose new directory");
        boolean rejected=false;
        try{Bootstrap.copyLocal(temp,new ByteArrayInputStream(new byte[32]),(n,t)->{});}
        catch(IOException e){rejected=true;}
        if(!rejected||temp.list().length!=0)throw new AssertionError("Bad import accepted or temp left behind");
        File archive=Bootstrap.copyLocal(temp,new FileInputStream(args[0]),(n,t)->{});
        if(!Bootstrap.verified(archive))throw new AssertionError();
        System.out.println("Invalid archive rejected. Pinned release verified.");
        archive.delete();temp.delete();
    }
}
