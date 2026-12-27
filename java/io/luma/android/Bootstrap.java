package io.luma.android;
import java.io.*;
import java.net.*;
import java.security.*;
import java.util.*;

public final class Bootstrap {
    static final String URL_V1="https://github.com/iyad02227-boop/Luma-Rootfs/releases/download/v1.0/luma-arm64-v1.tar.xz";
    static final long SIZE=261547380L;
    static final String HASH="f9dd3e3bc4bb528206548154803c64b6972ac7e90ad0b74443ee31d4a606f2ca";
    public interface Progress { void update(long bytes,long total); }
    public static boolean verified(File file) throws IOException,NoSuchAlgorithmException {
        return verified(file,SIZE,HASH);}
    static boolean verified(File file,long length,String hash)throws IOException,NoSuchAlgorithmException {
        if(file.length()!=length) return false;
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)){
            byte[] b=new byte[131072];
            for(int n;(n=in.read(b))!=-1;) digest.update(b,0,n);
        }
        StringBuilder out=new StringBuilder();
        for(byte b:digest.digest()) out.append(String.format(Locale.ROOT,"%02x",b&255));
        return hash.equals(out.toString());
    }
    public static synchronized File copyLocal(File dir,InputStream source,Progress progress)throws Exception{
        if(source==null)throw new IOException("Could not read the selected file.");
        File stage=new File(dir,"local-import.tmp");
        File archive=new File(dir,"luma-v1.tar.xz");
        try{
            try(InputStream in=source; OutputStream out=new FileOutputStream(stage)){
                byte[] buf=new byte[131072]; long count=0;
                for(int n;(n=in.read(buf))!=-1;){
                    count+=n;
                    if(count>SIZE)throw new IOException("Select the original luma-arm64-v1.tar.xz file.");
                    out.write(buf,0,n);progress.update(count,SIZE);
                }
            }
            if(!verified(stage))throw new IOException("File mismatch. Select the unmodified v1.0 archive.");
            if(!stage.renameTo(archive))throw new IOException("Could not store the imported archive.");
            return archive;
        }finally{stage.delete();}
    }
    static List<String> sources(String url){
        List<String> list=new ArrayList<>();list.add(url);
        String origin="https://cdimage.ubuntu.com/";
        if(url.startsWith(origin))for(String m:new String[]{"https://mirror.us.leaseweb.net/ubuntu-cdimage/",
            "https://mirrors.mit.edu/ubuntu-cdimage/","https://mirrors.ustc.edu.cn/ubuntu-cdimage/",
            "https://mirrors.tuna.tsinghua.edu.cn/ubuntu-cdimage/"})list.add(m+url.substring(origin.length()));
        return list;
    }
    static synchronized File fetch(File privateDir,Progress progress,int index,Guest.Log log) throws Exception {
        List<String> list=sources(Spec.urls[index]);
        Exception last=null;
        for(int i=0;i<list.size()*2;i++){
            String url=list.get(i%list.size()),host=URI.create(url).getHost();
            if(i>0){log.show("Retrying: "+host);Thread.sleep(2000);}
            else log.show("Connecting to "+host);
            try{return download(privateDir,progress,index,url);}
            catch(IOException e){
                if(Thread.currentThread().isInterrupted()||e instanceof InterruptedIOException&&!(e instanceof SocketTimeoutException))throw e;
                last=e;log.show("Download failed from "+host+": "+e.getMessage());
            }
        }
        throw new IOException("Could not download the Linux image. Check your internet connection (VPN, DNS or firewall) and try again. Last error: "+last.getMessage(),last);
    }
    private static File download(File privateDir,Progress progress,int index,String url) throws Exception {
        long length=Spec.bytes[index];
        String hash=Spec.hashes[index];
        File archive=new File(privateDir,"luma-v1.tar.xz");
        File part=new File(privateDir,hash.substring(0,12)+".part");
        if(verified(archive,length,hash)) return archive;
        long offset=part.length();
        if(offset==length && verified(part,length,hash)){
            if(!part.renameTo(archive))throw new IOException("Cannot finalize download");
            return archive;
        }
        if(offset>=length) offset=0;
        HttpURLConnection c=(HttpURLConnection)URI.create(url).toURL().openConnection();
        try {
            c.setConnectTimeout(20000);
            c.setReadTimeout(60000);
            c.setRequestProperty("Accept-Encoding","identity");
            if(offset>0)c.setRequestProperty("Range","bytes="+offset+"-");
            int code=c.getResponseCode();
            if(code==200) offset=0;
            else if(code!=206 || !("bytes "+offset+"-"+(length-1)+"/"+length).equals(c.getHeaderField("Content-Range")))
                throw new IOException("Unexpected download response "+code);
            try(InputStream in=c.getInputStream();OutputStream out=new FileOutputStream(part,offset>0)){
                byte[] b=new byte[131072];
                for(int n;(n=in.read(b))!=-1;){
                    if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
                    offset+=n;
                    if(offset>length)throw new IOException("Oversized archive");
                    out.write(b,0,n);
                    progress.update(offset,length);
                }
            }
        } finally { c.disconnect(); }
        if(part.length()<length)throw new IOException("Download was interrupted");
        if(!verified(part,length,hash)){part.delete();throw new IOException("Checksum mismatch");}
        if(!part.renameTo(archive))throw new IOException("Could not commit archive");
        return archive;
    }
}
