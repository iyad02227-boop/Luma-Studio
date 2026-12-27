package io.luma.android;
import java.io.*;
public class Check {
 public static void main(String[] a)throws Exception{
  File f=new File(a[0]), dst=new File(a[1]);
  if(!Bootstrap.verified(f)||!dst.mkdir())throw new IOException("Check archive or choose a new directory");
  for(File src:new File[]{f})
   Unpack.extract(new FileInputStream(src),dst,(n,max)->{});
  for(String path:new String[]{"usr/bin/bash","usr/local/bin/start-luma","usr/bin/openbox","usr/bin/luma-terminal"})
   if(!new File(dst,path).canExecute())throw new IOException(path);
  System.out.println("Legacy base extracted successfully.");
 }
}
