package io.luma.android;

import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.tukaani.xz.XZInputStream;

// Reader for the pinned GNU tar images. Install in a new private staging tree only.
final class Unpack {
    static String str(byte[] buf,int off,int len){
        int n=0;
        while(n<len && buf[off+n]!=0)n++;
        return new String(buf,off,n,StandardCharsets.UTF_8);
    }
    static Path safe(Path base,String name)throws IOException{
        Path p=base.resolve(name).normalize();
        if(!p.startsWith(base))throw new IOException("Outside root: "+name);
        return p;
    }
    static void extract(InputStream src,File folder,Bootstrap.Progress progress)throws Exception{
        extract(src,folder,progress,false,1024L<<20);
    }
    static void extract(InputStream src,File folder,Bootstrap.Progress progress,boolean gz,long expected)throws Exception{
        Path root=folder.toPath().toAbsolutePath().normalize();
        Map<Path,String> syms=new LinkedHashMap<>();
        byte[] h=new byte[512], buf=new byte[131072];
        String longName=null,longLink=null;
        long count=0;
        try(DataInputStream in=new DataInputStream(new BufferedInputStream(
                gz?new java.util.zip.GZIPInputStream(new BufferedInputStream(src),65536):new XZInputStream(new BufferedInputStream(src),65536),131072))){
            for(;;){
                in.readFully(h);
                if(h[0]==0)break;
                int kind=h[156]&255;
                long size=Long.parseLong(str(h,124,12).trim(),8);
                if(size<0 || size>(8L<<30))throw new IOException("Invalid size");
                int pad=(int)((512-size%512)%512);
                if(kind=='x'||kind=='g'){
                    if(size>buf.length)throw new IOException("Large PAX header");
                    in.readFully(buf,0,(int)size);
                    for(String row:str(buf,0,(int)size).split("\n")){
                        int space=row.indexOf(' ');
                        String prop=row.substring(space+1);
                        if(prop.startsWith("linkpath="))longLink=prop.substring(9);
                        if(prop.startsWith("path="))longName=prop.substring(5);
                    }
                }else if(kind=='L'||kind=='K'){
                    if(size>8192)throw new IOException("Invalid path length");
                    in.readFully(buf,0,(int)size);
                    if(kind=='L')longName=str(buf,0,(int)size);
                    else longLink=str(buf,0,(int)size);
                }else{
                    String name=longName!=null?longName:str(h,0,100);
                    if(longName==null&&str(h,257,6).equals("ustar")&&h[345]!=0)name=str(h,345,155)+"/"+name;
                    String target=longLink!=null?longLink:str(h,157,100);
                    longName=longLink=null;
                    Path p=safe(root,name);
                    if(!p.equals(root))Files.createDirectories(p.getParent());
                    if(kind=='5')Files.createDirectories(p);
                    else if(kind=='2')syms.put(p,target);
                    else if(kind=='1'){
                        Path original=safe(root,target);
                        if(!Files.isRegularFile(original,LinkOption.NOFOLLOW_LINKS))throw new IOException("Missing "+original);
                        try{Files.createLink(p,original);}
                        catch(IOException|UnsupportedOperationException e){syms.put(p,p.getParent().relativize(original).toString());}
                    }else if(kind=='0'||kind==0){
                        try(OutputStream out=Files.newOutputStream(p,StandardOpenOption.CREATE_NEW)){
                            long left=size;
                            while(left>0){
                                int n=(int)Math.min(buf.length,left);
                                in.readFully(buf,0,n);out.write(buf,0,n);left-=n;
                            }
                        }
                        if((Integer.parseInt(str(h,100,8).trim(),8)&0111)!=0&&!p.toFile().setExecutable(true,true))
                            throw new IOException("chmod "+p);
                    }else throw new IOException("Unknown tar entry "+kind+" "+name);
                    count+=size;
                    progress.update(count,expected);
                }
                in.readFully(buf,0,pad);
                if(Thread.interrupted())throw new InterruptedIOException();
            }
            while(in.read(buf)!=-1){}
        }
        // Linux absolute symlinks are resolved by PRoot at runtime.
        for(Map.Entry<Path,String> e:syms.entrySet())
            Files.createSymbolicLink(e.getKey(),Paths.get(e.getValue()));
    }
}
