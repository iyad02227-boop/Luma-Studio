package io.luma.android;
import android.app.*;
import android.content.*;
import android.os.*;
import io.luma.studio.R;
public class RunService extends Service {
    private PowerManager.WakeLock lock;
    public void onDestroy(){if(lock!=null&&lock.isHeld())lock.release();super.onDestroy();}
    public int onStartCommand(Intent i,int flags,int id){
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("linux","Running Linux",NotificationManager.IMPORTANCE_LOW));
        PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,Main.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),PendingIntent.FLAG_IMMUTABLE);
        startForeground(25,new Notification.Builder(this,"linux").setSmallIcon(R.drawable.keyboard)
            .setContentTitle("Luma Studio").setContentText("Linux is running. Tap to return.").setOngoing(true).setContentIntent(open).build());
        if(lock==null){lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"luma:linux");lock.setReferenceCounted(false);}
        lock.acquire();
        return START_NOT_STICKY;
    }
    public IBinder onBind(Intent i){return null;}
}
