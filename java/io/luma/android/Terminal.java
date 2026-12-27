package io.luma.android;
import android.view.*;
import android.view.inputmethod.*;
import android.content.*;
import android.graphics.*;
import android.widget.*;
import com.termux.terminal.*;
import com.termux.view.*;
import java.util.*;

final class Terminal implements TerminalSessionClient, TerminalViewClient {
    final Main a;
    final TerminalView view;
    final TerminalSession session;
    final Runnable finished;
    TextView ctrl,alt;
    int font=14;
    Terminal(Main main,ProcessBuilder pb,Spec s,String user,Runnable done){
        a=main;finished=done;
        LinearLayout layout=a.layout(true);
        layout.setBackgroundColor(Panel.bg);
        LinearLayout head=a.layout(false);a.pad(head,12,7);
        head.addView(a.icon(Spec.logos[s.os],26,0));a.space(head,10);
        a.weight(head,a.label(user+"  ·  "+s.name,16,Panel.fg,true));
        head.addView(a.glyph("settings","Session log",false,a::details));
        layout.addView(head,-1,-2);
        view=new TerminalView(main,null){
            @Override public void updateSize(){
                try{super.updateSize();}catch(RuntimeException|LinkageError e){
                    main.line("PTY error: "+e);main.runOnUiThread(()->main.end());
                }
            }
        };
        view.setTerminalViewClient(this);view.setFocusableInTouchMode(true);view.setTextSize(a.dp(font));view.setTypeface(Typeface.MONOSPACE);
        layout.addView(view,new LinearLayout.LayoutParams(-1,0,1));
        HorizontalScrollView scroll=new HorizontalScrollView(a);
        LinearLayout keys=a.layout(false);scroll.addView(keys);
        ctrl=a.button("Ctrl",false,v->toggle((TextView)v));alt=a.button("Alt",false,v->toggle((TextView)v));
        keys.addView(ctrl);keys.addView(alt);
        List<String> env=new ArrayList<>();
        for(Map.Entry<String,String> e:pb.environment().entrySet())env.add(e.getKey()+"="+e.getValue());
        session=new TerminalSession(pb.command().get(0),pb.directory().getAbsolutePath(),pb.command().toArray(new String[0]),env.toArray(new String[0]),2500,this);
        String[] names={"Esc","Tab","↑","↓","←","→","/","-","Home","End","Paste"};
        String[] codes={"\033","\t","\033[A","\033[B","\033[D","\033[C","/","-","\033[H","\033[F"};
        for(int i=0;i<names.length;i++){
            int j=i;a.space(keys,3);keys.addView(a.button(names[i],false,v->{if(j==codes.length)onPasteTextFromClipboard(session);else session.write(codes[j]);view.requestFocus();}));
        }
        layout.addView(scroll,-1,a.dp(49));a.setContentView(layout);view.attachSession(session);view.requestFocus();
    }
    void toggle(TextView t){t.setSelected(!t.isSelected());t.setTextColor(t.isSelected()?Panel.green:Panel.fg);view.requestFocus();}
    void close(){if(session.getPid()>0)session.finishIfRunning();}
    public float onScale(float s){if(s>1.09||s<.91){font=Math.max(8,Math.min(28,font+(s>1?1:-1)));view.setTextSize(a.dp(font));return 1;}return s;}
    public void onSingleTapUp(MotionEvent e){view.requestFocus();a.getSystemService(InputMethodManager.class).showSoftInput(view,0);}
    public boolean shouldBackButtonBeMappedToEscape(){return false;}
    public boolean shouldEnforceCharBasedInput(){return true;}
    public boolean shouldUseCtrlSpaceWorkaround(){return false;}
    public boolean isTerminalViewSelected(){return true;}
    public void copyModeChanged(boolean on){}
    public boolean onKeyDown(int code,KeyEvent e,TerminalSession t){return false;}
    public boolean onKeyUp(int code,KeyEvent e){return false;}
    public boolean onLongPress(MotionEvent e){return false;}
    public boolean readControlKey(){return ctrl.isSelected();}
    public boolean readAltKey(){return alt.isSelected();}
    public boolean readShiftKey(){return false;}
    public boolean readFnKey(){return false;}
    public boolean onCodePoint(int code,boolean down,TerminalSession t){if(ctrl.isSelected())toggle(ctrl);if(alt.isSelected())toggle(alt);return false;}
    public void onEmulatorSet(){}
    public void onTextChanged(TerminalSession s){view.onScreenUpdated();}
    public void onTitleChanged(TerminalSession s){}
    public void onSessionFinished(TerminalSession s){a.line("Terminal exit "+s.getExitStatus());finished.run();}
    public void onCopyTextToClipboard(TerminalSession s,String t){a.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Terminal",t));}
    public void onPasteTextFromClipboard(TerminalSession s){
        ClipData data=a.getSystemService(ClipboardManager.class).getPrimaryClip();
        if(data==null||data.getItemCount()==0||s.getEmulator()==null)return;
        String text=data.getItemAt(0).coerceToText(a).toString();
        if(text.contains("\n")||text.contains("\r"))new android.app.AlertDialog.Builder(a).setMessage("Paste multiple lines into Bash?").setPositiveButton("Paste",(d,i)->s.getEmulator().paste(text)).setNegativeButton("Cancel",null).show();
        else s.getEmulator().paste(text);
    }
    public void onBell(TerminalSession s){view.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);}
    public void onColorsChanged(TerminalSession s){view.invalidate();}
    public void onTerminalCursorStateChange(boolean on){}
    public Integer getTerminalCursorStyle(){return 0;}
    public void logError(String t,String msg){a.line(msg);}
    public void logWarn(String t,String msg){a.line(msg);}
    public void logInfo(String t,String msg){}
    public void logDebug(String t,String msg){}
    public void logVerbose(String t,String msg){}
    public void logStackTraceWithMessage(String t,String msg,Exception e){a.line(msg+" "+e);}
    public void logStackTrace(String t,Exception e){a.line(e.toString());}
}
