package io.luma.android;
import java.io.*;
public class ImagesCheck {
 public static void main(String[] a)throws Exception{
    for(int i=0;i<3;i++){
      String os=new String[]{"debian","ubuntu","arch"}[i];
      File src=new File(a[0],os+".gz");
      if(!Bootstrap.verified(src,Spec.bytes[i],Spec.hashes[i]))throw new IOException(os);
      File dst=new File(a[1],os);
      if(!dst.mkdirs())throw new IOException("New folder required");
      long[] n={0};Unpack.extract(new FileInputStream(src),dst,(c,t)->n[0]=c,true,Spec.expanded[i]);
      if(n[0]!=Spec.expanded[i]||!new File(dst,"usr/bin/bash").canExecute())throw new IOException(os+" invalid "+n[0]);
      System.out.println(os+" passed "+n[0]);
    }
 }
}
