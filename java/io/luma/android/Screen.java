package io.luma.android;
import android.content.*;
import android.graphics.*;
import android.view.*;
import android.view.inputmethod.*;
import android.text.InputType;
import android.os.*;
import java.util.*;

final class Screen extends View implements Rfb.Sink {
    final Bitmap image=Bitmap.createBitmap(Rfb.W,Rfb.H,Bitmap.Config.RGB_565);
    final RectF bounds=new RectF();
    final Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
    final Rfb r;
    boolean moved,multi,drag;
    float sx,sy,wheel,fx=Rfb.W/2f,fy=Rfb.H/2f;
    int px=Rfb.W/2,py=Rfb.H/2;
    boolean pending;
    float tapX,tapY;
    final Runnable click=()->single();
    void single(){if(pending){pending=false;removeCallbacks(click);press(1);}}
    void press(int b){r.pointer(px,py,b);r.pointer(px,py,0);}
    final Runnable hold=this::startDrag;
    void startDrag(){
        single();drag=true;r.pointer(px,py,1);
        performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
    }
    Screen(Context c,Rfb client){super(c);r=client;setFocusableInTouchMode(true);setBackgroundColor(Color.BLACK);r.pointer(px,py,0);}
    void move(float dx,float dy){
        float gain=1.25f*Rfb.W/Math.max(1,bounds.width());
        fx=Math.max(0,Math.min(Rfb.W-1,fx+dx*gain));fy=Math.max(0,Math.min(Rfb.H-1,fy+dy*gain));
        px=Math.round(fx);py=Math.round(fy);r.pointer(px,py,drag?1:0);
    }
    protected void onDetachedFromWindow(){removeCallbacks(click);removeCallbacks(hold);super.onDetachedFromWindow();}
    public boolean onTouchEvent(MotionEvent e){
        int action=e.getActionMasked();
        float x=e.getX(),y=e.getY();
        if(action==MotionEvent.ACTION_DOWN){
            requestFocus();moved=multi=drag=false;sx=x;sy=y;
            if(pending&&Math.hypot(x-tapX,y-tapY)>dp(48))single();
            postDelayed(hold,410);
        }else if(action==MotionEvent.ACTION_POINTER_DOWN){
            removeCallbacks(hold);single();multi=true;wheel=(y+e.getY(1))/2;
            if(drag){r.pointer(px,py,0);drag=false;}
        }else if(action==MotionEvent.ACTION_MOVE){
            if(multi){
                if(e.getPointerCount()>=2){
                    float mid=(y+e.getY(1))/2,step=dp(16);
                    for(int i=0;i<6&&Math.abs(mid-wheel)>=step;i++){
                        press(mid>wheel?8:16);wheel+=mid>wheel?step:-step;
                    }
                }
            }else if(moved||drag||Math.hypot(x-sx,y-sy)>dp(4)){
                removeCallbacks(hold);single();moved=true;move(x-sx,y-sy);sx=x;sy=y;
            }
        }else if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL){
            removeCallbacks(hold);
            if(drag)r.pointer(px,py,0);
            else if(action==MotionEvent.ACTION_UP&&!moved&&!multi){
                if(pending){removeCallbacks(click);pending=false;press(4);}
                else{pending=true;tapX=x;tapY=y;postDelayed(click,210);}
            }
            drag=false;
        }
        return true;
    }
    float dp(int value){return value*getResources().getDisplayMetrics().density;}
    final java.util.concurrent.atomic.AtomicBoolean repaint=new java.util.concurrent.atomic.AtomicBoolean();
    public void frame(int x,int y,int w,int h,int[] p){
        synchronized(image){image.setPixels(p,0,w,x,y,w,h);}
        if(!repaint.getAndSet(true))postInvalidateOnAnimation();
    }
    protected void onDraw(Canvas c){
        repaint.set(false);
        float scale=Math.min(getWidth()/(float)Rfb.W,getHeight()/(float)Rfb.H);
        float w=Rfb.W*scale,h=Rfb.H*scale,l=(getWidth()-w)/2,t=(getHeight()-h)/2;
        bounds.set(l,t,l+w,t+h);
        synchronized(image){c.drawBitmap(image,null,bounds,paint);}
    }
    public boolean onCheckIsTextEditor(){return true;}
    android.widget.TextView ctrl,alt;
    void updateModifiers(){
        for(android.widget.TextView t:new android.widget.TextView[]{ctrl,alt})
            t.setTextColor(t.isSelected()?0xff6df6cb:Color.WHITE);
    }
    void clearModifiers(){ctrl.setSelected(false);alt.setSelected(false);updateModifiers();}
    void typeKey(int sym){
        boolean c=ctrl.isSelected(),a=alt.isSelected();
        if(c)r.key(0xffe3,true);
        if(a)r.key(0xffe9,true);
        r.tap(sym);
        if(a)r.key(0xffe9,false);
        if(c)r.key(0xffe3,false);
        if(a||c)clearModifiers();
    }
    void text(CharSequence s){
        for(int i=0;i<s.length();){
            int c=Character.codePointAt(s,i);i+=Character.charCount(c);
            typeKey(c==10||c==13?0xff0d:c==9?0xff09:c<256?c:0x01000000|c);
        }
    }
    public InputConnection onCreateInputConnection(EditorInfo info){
        info.inputType=InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS|InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD;
        info.imeOptions=EditorInfo.IME_FLAG_NO_EXTRACT_UI|EditorInfo.IME_FLAG_NO_FULLSCREEN|EditorInfo.IME_ACTION_NONE|EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING;
        return new BaseInputConnection(this,false){
            int composing;
            private void undo(){while(composing>0){r.tap(0xff08);composing--;}}
            public boolean setComposingText(CharSequence s,int pos){undo();text(s);composing=Character.codePointCount(s,0,s.length());return true;}
            public boolean finishComposingText(){composing=0;return true;}
            public boolean commitText(CharSequence s,int pos){undo();text(s);return true;}
            public boolean deleteSurroundingText(int before,int after){
                composing=0;for(int i=0;i<Math.min(before,256);i++)r.tap(0xff08);
                for(int i=0;i<Math.min(after,256);i++)r.tap(0xffff);return true;
            }
            public boolean performEditorAction(int action){r.tap(0xff0d);return true;}
            public boolean sendKeyEvent(KeyEvent event){return dispatchKeyEvent(event);}
        };
    }
    final Map<Integer,Integer> pressed=new HashMap<>();
    public boolean onKeyDown(int key,KeyEvent e){
        int sym;
        switch(key){
            case KeyEvent.KEYCODE_ENTER:sym=0xff0d;break;
            case KeyEvent.KEYCODE_DEL:sym=0xff08;break;
            case KeyEvent.KEYCODE_FORWARD_DEL:sym=0xffff;break;
            case KeyEvent.KEYCODE_ESCAPE:sym=0xff1b;break;
            case KeyEvent.KEYCODE_TAB:sym=0xff09;break;
            case KeyEvent.KEYCODE_DPAD_LEFT:sym=0xff51;break;
            case KeyEvent.KEYCODE_DPAD_RIGHT:sym=0xff53;break;
            case KeyEvent.KEYCODE_DPAD_UP:sym=0xff52;break;
            case KeyEvent.KEYCODE_DPAD_DOWN:sym=0xff54;break;
            case KeyEvent.KEYCODE_CTRL_LEFT:case KeyEvent.KEYCODE_CTRL_RIGHT:sym=0xffe3;break;
            case KeyEvent.KEYCODE_SHIFT_LEFT:case KeyEvent.KEYCODE_SHIFT_RIGHT:sym=0xffe1;break;
            case KeyEvent.KEYCODE_ALT_LEFT:case KeyEvent.KEYCODE_ALT_RIGHT:sym=0xffe9;break;
            default:sym=e.getUnicodeChar(e.isShiftPressed()?KeyEvent.META_SHIFT_ON:0);
                if(sym==0)return super.onKeyDown(key,e);
                if(sym>255)sym|=0x01000000;
        }
        if(ctrl!=null&&(ctrl.isSelected()||alt.isSelected())){typeKey(sym);return true;}
        pressed.put(key,sym);r.key(sym,true);return true;
    }
    public boolean onKeyUp(int key,KeyEvent e){
        Integer sym=pressed.remove(key);
        if(sym==null)return super.onKeyUp(key,e);
        r.key(sym,false);return true;
    }
}
