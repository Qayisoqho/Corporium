"""Early Windows startup feedback, before importing the application or WebView.

Progress counts completed phases, never an estimate of seconds remaining. The
main window is handed over only after the page explicitly reports readiness.
"""
import ctypes
from ctypes import wintypes as W
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time

from corporium.paths import ASSET_ROOT

try:
    from corporium.app_info import VERSION as APP_VERSION
except Exception:
    APP_VERSION=''

STAGES=(('正在启动运行环境','Starting the runtime'),('正在检查项目','Checking the project'),
        ('正在保存安全快照','Saving a safety snapshot'),('正在准备项目数据','Preparing project data'),
        ('正在启动本地服务','Starting the local service'),('正在打开主窗口','Opening the main window'),
        ('正在准备页面与字体','Preparing the page and fonts'))
PROJECT_STEPS=(('核对项目版本','Checking project version'),('准备语言与历史记录','Preparing languages and history'),
               ('准备词典与句子','Preparing dictionary and sentences'),('准备标注、媒体与研究工作区','Preparing annotations, media and workspaces'),
               ('准备检索与关联','Preparing search and associations'),('核对旧格式迁移','Checking format migration'))


def _argb(a,r,g,b):
    return ((a&0xFF)<<24)|((r&0xFF)<<16)|((g&0xFF)<<8)|(b&0xFF)


def _bgr(r,g,b):
    return ((b&0xFF)<<16)|((g&0xFF)<<8)|(r&0xFF)


THEMES={
    'docoid':{
        'bg_hex':'#ffffff',
        'spine_top':(27,85,145),'spine_bottom':(18,59,104),'spine_glow':(114,178,242),
        'spine_edge':(255,255,255,34),'badge_bg':(255,255,255,26),'badge_border':(255,255,255,62),
        'mark_rgb':(255,255,255),'wave_rgb':(219,233,247),
        'surface_top':(255,255,255),'surface_bottom':(248,250,253),'border':(214,222,232),
        'divider':(233,237,243),'detail_bg':(245,248,252),'detail_border':(227,233,241),
        'ink':(31,41,55),'muted':(93,105,120),'brand':(23,76,130),
        'pill_bg':(234,241,248),'pill_ink':(24,91,157),
        'track':(229,235,243),'fill_start':(24,91,157),'fill_end':(54,132,206),
        'shimmer':(255,255,255,155),'pip_idle':(214,222,232),'pip_done':(24,91,157),'pip_halo':(24,91,157),
        'min_hover':(238,242,247),'min_press':(226,233,242),'min_ink':(93,105,120),'min_ink_hover':(31,41,55),
    },
    'docoid-crimson':{
        'bg_hex':'#fcfbf9',
        'spine_top':(139,61,67),'spine_bottom':(101,41,46),'spine_glow':(228,154,160),
        'spine_edge':(255,255,255,34),'badge_bg':(255,255,255,24),'badge_border':(255,255,255,58),
        'mark_rgb':(255,251,249),'wave_rgb':(244,223,223),
        'surface_top':(252,251,249),'surface_bottom':(247,243,239),'border':(221,214,209),
        'divider':(234,228,224),'detail_bg':(246,242,239),'detail_border':(230,223,218),
        'ink':(44,40,40),'muted':(104,95,94),'brand':(125,54,59),
        'pill_bg':(244,232,231),'pill_ink':(125,54,59),
        'track':(234,227,223),'fill_start':(135,61,66),'fill_end':(179,92,99),
        'shimmer':(255,250,248,148),'pip_idle':(221,214,209),'pip_done':(135,61,66),'pip_halo':(135,61,66),
        'min_hover':(243,236,233),'min_press':(234,224,220),'min_ink':(104,95,94),'min_ink_hover':(44,40,40),
    },
    'dawoid':{
        'bg_hex':'#1e2228',
        'spine_top':(24,29,36),'spine_bottom':(17,20,25),'spine_glow':(121,173,223),
        'spine_edge':(50,57,69,255),'badge_bg':(34,41,52,235),'badge_border':(156,198,238,76),
        'mark_rgb':(156,198,238),'wave_rgb':(140,185,230),
        'surface_top':(30,34,40),'surface_bottom':(25,29,34),'border':(54,62,74),
        'divider':(44,51,61),'detail_bg':(24,28,33),'detail_border':(45,52,63),
        'ink':(232,237,244),'muted':(176,186,201),'brand':(232,237,244),
        'pill_bg':(40,52,68),'pill_ink':(168,204,239),
        'track':(45,52,63),'fill_start':(96,151,207),'fill_end':(144,195,242),
        'shimmer':(255,255,255,115),'pip_idle':(60,69,83),'pip_done':(121,173,223),'pip_halo':(121,173,223),
        'min_hover':(42,49,60),'min_press':(52,61,74),'min_ink':(176,186,201),'min_ink_hover':(232,237,244),
    },
}


def normalize_theme(value):
    if value=='night':return 'dawoid'
    return value if value in THEMES else 'docoid'


def settings_home(argv):
    def argument(name):
        try:return argv[argv.index(name)+1]
        except (ValueError,IndexError):return None
    base=argument('--self-test') or argument('--smoke-test') or os.environ.get('LOCALAPPDATA',str(Path.home()))
    return Path(base)/('Corporium-dev' if '--dev' in argv else 'Corporium')


def preferences(value):
    value=value if isinstance(value,dict) else {}
    size=value.get('scale',1)
    size=float(size) if isinstance(size,(int,float)) and .5<=size<=3 else 1
    font=value.get('font','system-ui')
    if not isinstance(font,str) or not font.strip() or len(font)>120:font='system-ui'
    fallback_font=value.get('fallback_font','')
    if not isinstance(fallback_font,str) or len(fallback_font)>120:fallback_font=''
    weight=value.get('weight',400)
    weight=int(weight) if isinstance(weight,(int,float)) and 100<=weight<=900 else 400
    theme=normalize_theme(value.get('theme'))
    reduced_motion=value.get('reduced_motion') is True
    return dict(scale=size,font=font,fallback_font=fallback_font.strip(),weight=weight,italic=value.get('italic') is True,theme=theme,reduced_motion=reduced_motion)


def system_ui_font():
    """Use Windows' message font for the early native progress window.

    CSS generic family names are not installed face names; passing system-ui
    to CreateFontW would silently choose an unrelated GDI fallback instead.
    """
    class LogFont(ctypes.Structure):
        _fields_=[(name,W.LONG) for name in ('height','width','escapement','orientation','weight')]+[
            (name,W.BYTE) for name in ('italic','underline','strikeout','charset','out_precision','clip_precision','quality','pitch')]+[('face',W.WCHAR*32)]
    class Metrics(ctypes.Structure):
        _fields_=[('size',W.UINT)]+[(name,ctypes.c_int) for name in ('border','scroll_width','scroll_height','caption_width','caption_height')]+[
            ('caption',LogFont),('small_width',ctypes.c_int),('small_height',ctypes.c_int),('small',LogFont),
            ('menu_width',ctypes.c_int),('menu_height',ctypes.c_int),('menu',LogFont),('status',LogFont),('message',LogFont),('padded_border',ctypes.c_int)]
    try:
        metrics=Metrics();metrics.size=ctypes.sizeof(metrics)
        if ctypes.WinDLL('user32',use_last_error=True).SystemParametersInfoW(0x29,metrics.size,ctypes.byref(metrics),0) and metrics.message.face:
            return metrics.message.face
    except (AttributeError,OSError):pass
    return 'Segoe UI'


def system_reduced_motion():
    try:
        enabled=W.BOOL(1)
        if ctypes.WinDLL('user32',use_last_error=True).SystemParametersInfoW(0x1042,0,ctypes.byref(enabled),0):
            return not bool(enabled.value)
    except (AttributeError,OSError):pass
    return False


def _asset_root():
    return ASSET_ROOT


class _PointF(ctypes.Structure):
    _fields_=[('x',ctypes.c_float),('y',ctypes.c_float)]


class _ColorMatrix(ctypes.Structure):
    _fields_=[('m',(ctypes.c_float*5)*5)]


class _GdiplusStartupInput(ctypes.Structure):
    _fields_=[('GdiplusVersion',W.UINT),('DebugEventCallback',ctypes.c_void_p),
              ('SuppressBackgroundThread',W.BOOL),('SuppressExternalCodecs',W.BOOL)]


class _Margins(ctypes.Structure):
    _fields_=[('left',ctypes.c_int),('right',ctypes.c_int),('top',ctypes.c_int),('bottom',ctypes.c_int)]


class _TrackMouseEvent(ctypes.Structure):
    _fields_=[('cbSize',W.DWORD),('dwFlags',W.DWORD),('hwndTrack',W.HWND),('dwHoverTime',W.DWORD)]


class _BitmapInfoHeader(ctypes.Structure):
    _fields_=[('biSize',W.DWORD),('biWidth',W.LONG),('biHeight',W.LONG),('biPlanes',W.WORD),('biBitCount',W.WORD),
              ('biCompression',W.DWORD),('biSizeImage',W.DWORD),('biXPelsPerMeter',W.LONG),('biYPelsPerMeter',W.LONG),
              ('biClrUsed',W.DWORD),('biClrImportant',W.DWORD)]


class _BitmapInfo(ctypes.Structure):
    _fields_=[('bmiHeader',_BitmapInfoHeader),('bmiColors',W.DWORD*3)]


class _PaintStruct(ctypes.Structure):
    _fields_=[('hdc',W.HDC),('fErase',W.BOOL),('rcPaint',W.RECT),('fRestore',W.BOOL),('fIncUpdate',W.BOOL),('rgbReserved',W.BYTE*32)]


class _GdiPlus:
    """Thin, zero-dependency ctypes wrapper around Windows gdiplus.dll."""
    def __init__(self):
        self.dll=None;self.token=ctypes.c_void_p()
        try:
            g=ctypes.WinDLL('gdiplus',use_last_error=True)
            g.GdiplusStartup.argtypes=(ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(_GdiplusStartupInput),ctypes.c_void_p)
            g.GdiplusStartup.restype=ctypes.c_int
            g.GdiplusShutdown.argtypes=(ctypes.c_void_p,)
            g.GdipCreateFromHDC.argtypes=(W.HDC,ctypes.POINTER(ctypes.c_void_p));g.GdipCreateFromHDC.restype=ctypes.c_int
            g.GdipDeleteGraphics.argtypes=(ctypes.c_void_p,);g.GdipDeleteGraphics.restype=ctypes.c_int
            g.GdipSetSmoothingMode.argtypes=(ctypes.c_void_p,ctypes.c_int);g.GdipSetSmoothingMode.restype=ctypes.c_int
            g.GdipSetInterpolationMode.argtypes=(ctypes.c_void_p,ctypes.c_int);g.GdipSetInterpolationMode.restype=ctypes.c_int
            g.GdipSetPixelOffsetMode.argtypes=(ctypes.c_void_p,ctypes.c_int);g.GdipSetPixelOffsetMode.restype=ctypes.c_int
            g.GdipSetClipPath.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int);g.GdipSetClipPath.restype=ctypes.c_int
            g.GdipSetClipRect.argtypes=(ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_int);g.GdipSetClipRect.restype=ctypes.c_int
            g.GdipResetClip.argtypes=(ctypes.c_void_p,);g.GdipResetClip.restype=ctypes.c_int
            g.GdipCreateSolidFill.argtypes=(W.DWORD,ctypes.POINTER(ctypes.c_void_p));g.GdipCreateSolidFill.restype=ctypes.c_int
            g.GdipCreateLineBrush.argtypes=(ctypes.POINTER(_PointF),ctypes.POINTER(_PointF),W.DWORD,W.DWORD,ctypes.c_int,ctypes.POINTER(ctypes.c_void_p));g.GdipCreateLineBrush.restype=ctypes.c_int
            g.GdipCreatePath.argtypes=(ctypes.c_int,ctypes.POINTER(ctypes.c_void_p));g.GdipCreatePath.restype=ctypes.c_int
            g.GdipDeletePath.argtypes=(ctypes.c_void_p,);g.GdipDeletePath.restype=ctypes.c_int
            g.GdipAddPathArc.argtypes=(ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float);g.GdipAddPathArc.restype=ctypes.c_int
            g.GdipAddPathEllipse.argtypes=(ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float);g.GdipAddPathEllipse.restype=ctypes.c_int
            g.GdipClosePathFigure.argtypes=(ctypes.c_void_p,);g.GdipClosePathFigure.restype=ctypes.c_int
            g.GdipCreatePathGradientFromPath.argtypes=(ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p));g.GdipCreatePathGradientFromPath.restype=ctypes.c_int
            g.GdipSetPathGradientCenterColor.argtypes=(ctypes.c_void_p,W.DWORD);g.GdipSetPathGradientCenterColor.restype=ctypes.c_int
            g.GdipSetPathGradientSurroundColorsWithCount.argtypes=(ctypes.c_void_p,ctypes.POINTER(W.DWORD),ctypes.POINTER(ctypes.c_int));g.GdipSetPathGradientSurroundColorsWithCount.restype=ctypes.c_int
            g.GdipDeleteBrush.argtypes=(ctypes.c_void_p,);g.GdipDeleteBrush.restype=ctypes.c_int
            g.GdipCreatePen1.argtypes=(W.DWORD,ctypes.c_float,ctypes.c_int,ctypes.POINTER(ctypes.c_void_p));g.GdipCreatePen1.restype=ctypes.c_int
            g.GdipDeletePen.argtypes=(ctypes.c_void_p,);g.GdipDeletePen.restype=ctypes.c_int
            g.GdipFillPath.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p);g.GdipFillPath.restype=ctypes.c_int
            g.GdipDrawPath.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p);g.GdipDrawPath.restype=ctypes.c_int
            g.GdipFillRectangle.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float);g.GdipFillRectangle.restype=ctypes.c_int
            g.GdipFillEllipse.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float);g.GdipFillEllipse.restype=ctypes.c_int
            g.GdipDrawEllipse.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float);g.GdipDrawEllipse.restype=ctypes.c_int
            g.GdipDrawLine.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float);g.GdipDrawLine.restype=ctypes.c_int
            g.GdipLoadImageFromFile.argtypes=(W.LPCWSTR,ctypes.POINTER(ctypes.c_void_p));g.GdipLoadImageFromFile.restype=ctypes.c_int
            g.GdipDisposeImage.argtypes=(ctypes.c_void_p,);g.GdipDisposeImage.restype=ctypes.c_int
            g.GdipGetImageWidth.argtypes=(ctypes.c_void_p,ctypes.POINTER(W.UINT));g.GdipGetImageWidth.restype=ctypes.c_int
            g.GdipGetImageHeight.argtypes=(ctypes.c_void_p,ctypes.POINTER(W.UINT));g.GdipGetImageHeight.restype=ctypes.c_int
            g.GdipCreateImageAttributes.argtypes=(ctypes.POINTER(ctypes.c_void_p),);g.GdipCreateImageAttributes.restype=ctypes.c_int
            g.GdipDisposeImageAttributes.argtypes=(ctypes.c_void_p,);g.GdipDisposeImageAttributes.restype=ctypes.c_int
            g.GdipSetImageAttributesColorMatrix.argtypes=(ctypes.c_void_p,ctypes.c_int,W.BOOL,ctypes.POINTER(_ColorMatrix),ctypes.c_void_p,ctypes.c_int);g.GdipSetImageAttributesColorMatrix.restype=ctypes.c_int
            g.GdipDrawImageRectRect.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)
            g.GdipDrawImageRectRect.restype=ctypes.c_int
            inp=_GdiplusStartupInput(1,None,0,0)
            if g.GdiplusStartup(ctypes.byref(self.token),ctypes.byref(inp),None)==0:
                self.dll=g
        except (AttributeError,OSError):
            self.dll=None

    def shutdown(self):
        if self.dll and self.token.value:
            try:self.dll.GdiplusShutdown(self.token)
            except Exception:pass
            self.token=ctypes.c_void_p();self.dll=None

    def round_rect_path(self,x,y,w,h,r):
        g=self.dll;path=ctypes.c_void_p()
        g.GdipCreatePath(0,ctypes.byref(path))
        d=max(1.0,min(r*2.0,w,h))
        g.GdipAddPathArc(path,x,y,d,d,180.0,90.0)
        g.GdipAddPathArc(path,x+w-d,y,d,d,270.0,90.0)
        g.GdipAddPathArc(path,x+w-d,y+h-d,d,d,0.0,90.0)
        g.GdipAddPathArc(path,x,y+h-d,d,d,90.0,90.0)
        g.GdipClosePathFigure(path)
        return path

    def fill_round_rect(self,gfx,x,y,w,h,r,brush):
        path=self.round_rect_path(x,y,w,h,r)
        self.dll.GdipFillPath(gfx,brush,path)
        self.dll.GdipDeletePath(path)

    def stroke_round_rect(self,gfx,x,y,w,h,r,color,width=1.0):
        g=self.dll;pen=ctypes.c_void_p()
        g.GdipCreatePen1(color,width,2,ctypes.byref(pen))
        path=self.round_rect_path(x,y,w,h,r)
        g.GdipDrawPath(gfx,pen,path)
        g.GdipDeletePath(path);g.GdipDeletePen(pen)

    def fill_radial_glow(self,gfx,cx,cy,rx,ry,center_color,edge_color):
        g=self.dll;path=ctypes.c_void_p();brush=ctypes.c_void_p()
        g.GdipCreatePath(0,ctypes.byref(path))
        g.GdipAddPathEllipse(path,cx-rx,cy-ry,rx*2.0,ry*2.0)
        if g.GdipCreatePathGradientFromPath(path,ctypes.byref(brush))==0:
            g.GdipSetPathGradientCenterColor(brush,center_color)
            surround=(W.DWORD*1)(edge_color);count=ctypes.c_int(1)
            g.GdipSetPathGradientSurroundColorsWithCount(brush,surround,ctypes.byref(count))
            g.GdipFillPath(gfx,brush,path)
            g.GdipDeleteBrush(brush)
        g.GdipDeletePath(path)

    def fill_line_grad(self,gfx,x,y,w,h,p1,p2,c1,c2,radius=0.0):
        g=self.dll;brush=ctypes.c_void_p()
        if g.GdipCreateLineBrush(ctypes.byref(_PointF(*p1)),ctypes.byref(_PointF(*p2)),c1,c2,3,ctypes.byref(brush))==0:
            if radius>0:self.fill_round_rect(gfx,x,y,w,h,radius,brush)
            else:g.GdipFillRectangle(gfx,brush,x,y,w,h)
            g.GdipDeleteBrush(brush)

    def draw_tinted_image(self,gfx,img,x,y,w,h,rgb,alpha=1.0):
        g=self.dll;iw=W.UINT();ih=W.UINT()
        g.GdipGetImageWidth(img,ctypes.byref(iw));g.GdipGetImageHeight(img,ctypes.byref(ih))
        attrs=ctypes.c_void_p()
        if g.GdipCreateImageAttributes(ctypes.byref(attrs))==0:
            cm=_ColorMatrix()
            cm.m[0][0]=rgb[0]/255.0;cm.m[1][1]=rgb[1]/255.0;cm.m[2][2]=rgb[2]/255.0
            cm.m[3][3]=alpha;cm.m[4][4]=1.0
            g.GdipSetImageAttributesColorMatrix(attrs,0,1,ctypes.byref(cm),None,0)
            g.GdipDrawImageRectRect(gfx,img,x,y,w,h,0.0,0.0,float(iw.value),float(ih.value),2,attrs,None,None)
            g.GdipDisposeImageAttributes(attrs)


class Startup:
    def __init__(self,argv):
        self.home=settings_home(argv)
        try:self.settings=json.loads((self.home/'desktop.json').read_text('utf-8'))
        except (OSError,ValueError):self.settings={}
        if not isinstance(self.settings,dict):self.settings={}
        self.english=self.settings.get('ui_language')=='en'
        self.style=preferences(self.settings.get('startup_ui'))
        self.dev='--dev' in argv
        self.reduced_motion=self.style['reduced_motion'] or system_reduced_motion()
        self.number=1;self.detail='';self.hwnd=None;self.closed=False;self.error=False
        self._ratio=0.0;self._finish_state='ready'
        self._initial_path=''
        try:self._initial_path=argv[argv.index('--project')+1]
        except (ValueError,IndexError):self._initial_path=self.settings.get('last_project') or ''
        self.ready=threading.Event();self.started=time.perf_counter();self.events=[]
        self.mutex=None;self.thread=None
        self.title=('Corporium · Development' if self.english else 'Corporium · 开发版') if self.dev else 'Corporium'
        self.splash_title=self.title+(' — Starting' if self.english else ' — 正在启动')
        self.smoke='--smoke-test' in argv
        self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        self.kernel.CreateMutexW.restype=W.HANDLE
        self.kernel.CreateMutexW.argtypes=(W.LPVOID,W.BOOL,W.LPCWSTR)
        if not self.smoke:
            self.mutex=self.kernel.CreateMutexW(None,False,'Local\\CorporiumDesktop'+('Dev' if self.dev else ''))
            if ctypes.get_last_error()==183:
                user=ctypes.WinDLL('user32',use_last_error=True)
                user.FindWindowW.restype=W.HWND;user.FindWindowW.argtypes=(W.LPCWSTR,W.LPCWSTR)
                user.ShowWindow.argtypes=(W.HWND,ctypes.c_int);user.SetForegroundWindow.argtypes=(W.HWND,)
                for title in (self.splash_title,self.title,'Corporium · Development','Corporium · 开发版'):
                    hwnd=user.FindWindowW(None,title)
                    if hwnd:user.ShowWindow(hwnd,9);user.SetForegroundWindow(hwnd);break
                self.release();raise SystemExit(0)
        self.thread=threading.Thread(target=self.run,name='startup-window',daemon=True)
        self.thread.start();self.ready.wait(2)

    def stage(self,number,detail='',*,_ratio=None):
        if self.closed:return
        self.number=max(self.number,min(len(STAGES),number));self.detail=str(detail)
        base=(self.number-1)/len(STAGES)
        target=base if _ratio is None else max(base,min((len(STAGES)-0.08)/len(STAGES),_ratio))
        self._ratio=max(getattr(self,'_ratio',0.0),target)
        self.events.append(dict(stage=self.number,detail=self.detail,ms=round((time.perf_counter()-self.started)*1000)))
        if self.hwnd:self.user.PostMessageW(self.hwnd,0x8001,0,0)

    def finish(self,state='ready'):
        if self.closed:return
        self._finish_state=state
        self.events.append(dict(stage=state,ms=round((time.perf_counter()-self.started)*1000)))
        self.closed=True
        if self.hwnd:self.user.PostMessageW(self.hwnd,0x8002,0,0)

    def project_progress(self,step,total):
        frac=max(0.0,min(1.0,(step-0.35)/max(1,total)))
        self.stage(4,f'{PROJECT_STEPS[step-1][self.english]} ({step}/{total})',_ratio=(3+frac)/len(STAGES))

    def backup_progress(self,done,total):
        frac=max(0.0,min(1.0,done/max(1,total)))
        percent=round(100*frac)
        self.stage(3,(f'Safety snapshot: {percent}% copied' if self.english else f'安全快照：已复制 {percent}%'),_ratio=(2+frac)/len(STAGES))

    def release(self):
        if self.mutex:
            self.kernel.CloseHandle.argtypes=(W.HANDLE,)
            self.kernel.CloseHandle(self.mutex);self.mutex=None

    def run(self):
        try:self._window()
        except Exception:
            import logging
            logging.exception('Startup progress window failed')
        finally:self.ready.set()

    def _window(self):
        user=self.user=ctypes.WinDLL('user32',use_last_error=True)
        gdi=ctypes.WinDLL('gdi32',use_last_error=True)
        dwm=None
        try:dwm=ctypes.WinDLL('dwmapi',use_last_error=True)
        except OSError:dwm=None
        user.SetThreadDpiAwarenessContext.argtypes=(ctypes.c_void_p,)
        user.SetThreadDpiAwarenessContext.restype=ctypes.c_void_p
        previous_dpi=user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        dpi=user.GetDpiForSystem()/96.0
        LRESULT=ctypes.c_ssize_t
        proc_type=ctypes.WINFUNCTYPE(LRESULT,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
        class Class(ctypes.Structure):
            _fields_=[('style',W.UINT),('proc',proc_type),('cls',ctypes.c_int),('win',ctypes.c_int),
                      ('instance',W.HINSTANCE),('icon',W.HICON),('cursor',W.HANDLE),('brush',W.HBRUSH),
                      ('menu',W.LPCWSTR),('name',W.LPCWSTR)]
        user.DefWindowProcW.restype=LRESULT;user.DefWindowProcW.argtypes=(W.HWND,W.UINT,W.WPARAM,W.LPARAM)
        user.CreateWindowExW.restype=W.HWND
        user.CreateWindowExW.argtypes=(W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,W.HWND,W.HMENU,W.HINSTANCE,W.LPVOID)
        user.SendMessageW.restype=LRESULT;user.SendMessageW.argtypes=(W.HWND,W.UINT,W.WPARAM,W.LPARAM)
        user.PostMessageW.argtypes=(W.HWND,W.UINT,W.WPARAM,W.LPARAM)
        user.ShowWindow.argtypes=(W.HWND,ctypes.c_int);user.UpdateWindow.argtypes=(W.HWND,)
        user.DestroyWindow.argtypes=(W.HWND,);user.GetClientRect.argtypes=(W.HWND,ctypes.POINTER(W.RECT))
        user.RegisterClassW.argtypes=(ctypes.POINTER(Class),)
        user.UnregisterClassW.argtypes=(W.LPCWSTR,W.HINSTANCE)
        user.LoadCursorW.argtypes=(W.HINSTANCE,W.LPCWSTR);user.LoadCursorW.restype=W.HANDLE
        user.LoadImageW.argtypes=(W.HINSTANCE,W.LPCWSTR,W.UINT,ctypes.c_int,ctypes.c_int,W.UINT);user.LoadImageW.restype=W.HANDLE
        user.DestroyIcon.argtypes=(W.HICON,)
        user.GetSystemMenu.argtypes=(W.HWND,W.BOOL);user.GetSystemMenu.restype=W.HMENU
        user.EnableMenuItem.argtypes=(W.HMENU,W.UINT,W.UINT)
        user.SetLayeredWindowAttributes.argtypes=(W.HWND,W.COLORREF,W.BYTE,W.DWORD)
        user.SetTimer.argtypes=(W.HWND,ctypes.c_size_t,W.UINT,ctypes.c_void_p);user.SetTimer.restype=ctypes.c_size_t
        user.KillTimer.argtypes=(W.HWND,ctypes.c_size_t)
        user.InvalidateRect.argtypes=(W.HWND,ctypes.c_void_p,W.BOOL)
        user.BeginPaint.argtypes=(W.HWND,ctypes.POINTER(_PaintStruct));user.BeginPaint.restype=W.HDC
        user.EndPaint.argtypes=(W.HWND,ctypes.POINTER(_PaintStruct))
        user.DrawTextW.argtypes=(W.HDC,W.LPCWSTR,ctypes.c_int,ctypes.POINTER(W.RECT),W.UINT);user.DrawTextW.restype=ctypes.c_int
        user.ScreenToClient.argtypes=(W.HWND,ctypes.POINTER(W.POINT))
        user.TrackMouseEvent.argtypes=(ctypes.POINTER(_TrackMouseEvent),)
        user.SetCapture.argtypes=(W.HWND,);user.ReleaseCapture.argtypes=()
        user.GetDC.argtypes=(W.HWND,);user.GetDC.restype=W.HDC;user.ReleaseDC.argtypes=(W.HWND,W.HDC)
        self.kernel.GetModuleHandleW.restype=W.HMODULE;self.kernel.GetModuleHandleW.argtypes=(W.LPCWSTR,)
        gdi.CreateFontW.restype=W.HFONT
        gdi.CreateFontW.argtypes=(ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,W.DWORD,W.DWORD,W.DWORD,W.DWORD,W.DWORD,W.DWORD,W.DWORD,W.DWORD,W.LPCWSTR)
        gdi.DeleteObject.argtypes=(W.HGDIOBJ,)
        gdi.SelectObject.argtypes=(W.HDC,W.HGDIOBJ);gdi.SelectObject.restype=W.HGDIOBJ
        gdi.CreateCompatibleDC.argtypes=(W.HDC,);gdi.CreateCompatibleDC.restype=W.HDC
        gdi.DeleteDC.argtypes=(W.HDC,)
        gdi.CreateDIBSection.argtypes=(W.HDC,ctypes.POINTER(_BitmapInfo),W.UINT,ctypes.POINTER(ctypes.c_void_p),W.HANDLE,W.DWORD)
        gdi.CreateDIBSection.restype=W.HBITMAP
        gdi.BitBlt.argtypes=(W.HDC,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,W.HDC,ctypes.c_int,ctypes.c_int,W.DWORD)
        gdi.SetBkMode.argtypes=(W.HDC,ctypes.c_int)
        gdi.SetTextColor.argtypes=(W.HDC,W.COLORREF)
        gdi.AddFontResourceExW.argtypes=(W.LPCWSTR,W.DWORD,ctypes.c_void_p);gdi.AddFontResourceExW.restype=ctypes.c_int
        gdi.RemoveFontResourceExW.argtypes=(W.LPCWSTR,W.DWORD,ctypes.c_void_p);gdi.RemoveFontResourceExW.restype=W.BOOL

        root=_asset_root()
        palette=THEMES[normalize_theme(self.style.get('theme'))]
        private_fonts=[]
        for rel in ('font/Junicode/Junicode.ttf','font/STIXTwoText/STIXTwoText-Regular.ttf','font/STIXTwoText/STIXTwoText-SemiBold.ttf'):
            fpath=root/rel
            if fpath.is_file() and gdi.AddFontResourceExW(str(fpath),0x10,None)>0:
                private_fonts.append(str(fpath))

        gp=_GdiPlus()
        brand_img=ctypes.c_void_p()
        mask_path=root/'web'/'corporium-brand-mask.png'
        if gp.dll and mask_path.is_file():
            if gp.dll.GdipLoadImageFromFile(str(mask_path),ctypes.byref(brand_img))!=0:
                brand_img=ctypes.c_void_p()

        app_icon=None
        ico_path=root/'packaging'/'Corporium.ico'
        if ico_path.is_file():
            app_icon=user.LoadImageW(None,str(ico_path),1,0,0,0x10|0x40)

        # Read shared interface role sizes from ui-standards.css before web CSS can load.
        css=(root/'web'/'ui-standards.css').read_text('utf-8')
        def role(name,fallback):
            match=re.search(r'--ui-'+name+r'-size:\s*([.\d]+)rem',css)
            return float(match[1])*16.0 if match else fallback
        ui_scale=max(0.9,min(self.style['scale'],1.5))
        scale=ui_scale*dpi
        text_px=role('text',15.0)*scale
        help_px=role('help',14.0)*scale
        heading_px=role('heading',18.0)*scale
        brand_px=round(heading_px*1.38)
        badge_px=max(11.0*dpi,help_px*0.84)

        family=self.style['font']
        if family in ('system-ui','sans-serif'):family=system_ui_font()
        # GDI font-linking maps Latin-only bundled serif faces (STIX Two Text / Junicode)
        # to SimSun for CJK. Prefer the user's secondary CJK UI font when showing Chinese UI.
        cjk_family=family
        if not self.english and family in ('STIX Two Text','Junicode','Georgia','Times New Roman','serif'):
            cjk_family=self.style.get('fallback_font') or system_ui_font()
        italic_flag=int(self.style['italic'])
        base_weight=self.style['weight']
        strong_weight=max(600,base_weight)

        def mkfont(px,weight,face,italic=0):
            return gdi.CreateFontW(-max(10,round(px)),0,0,0,weight,italic,0,0,1,0,0,5,0,face)

        fonts={
            'brand':mkfont(brand_px,400,'Junicode',0),
            'badge':mkfont(badge_px,600,family,0),
            'sub':mkfont(help_px*0.96,base_weight,cjk_family,italic_flag),
            'stage':mkfont(text_px*1.04,strong_weight,cjk_family,italic_flag),
            'meta':mkfont(help_px,base_weight,cjk_family,italic_flag),
            'detail':mkfont(help_px*0.96,base_weight,cjk_family,italic_flag),
        }

        spine_w=round(126*dpi*min(ui_scale,1.22))
        pad_x=round(26*dpi)
        pad_y=round(22*dpi)
        width=round(590*dpi*min(ui_scale,1.28))
        work_area=W.RECT()
        user.SystemParametersInfoW(48,0,ctypes.byref(work_area),0)
        if work_area.right>work_area.left:
            width=min(width,work_area.right-work_area.left-round(24*dpi))

        # Estimate detail box height for full path wrapping without truncation.
        content_w=max(round(200*dpi),width-spine_w-pad_x*2)
        detail_inner_w=max(round(160*dpi),content_w-round(22*dpi))
        def measure_text(font_h,text,max_w):
            sdc=user.GetDC(None);mdc=gdi.CreateCompatibleDC(sdc)
            old=gdi.SelectObject(mdc,font_h)
            rc=W.RECT(0,0,max_w,0)
            user.DrawTextW(mdc,text,-1,ctypes.byref(rc),0x400|0x10|0x2000|0x800)  # CALCRECT|WORDBREAK|EDITCONTROL|NOPREFIX
            gdi.SelectObject(mdc,old);gdi.DeleteDC(mdc);user.ReleaseDC(None,sdc)
            return rc.right,rc.bottom

        sample_detail=self._initial_path or ('Corporium is starting. This window will close when the page is ready.' if self.english else 'Corporium 已启动，页面准备好后会自动打开。')
        _,single_help_h=measure_text(fonts['detail'],'Ag中文',detail_inner_w)
        _,sample_detail_h=measure_text(fonts['detail'],sample_detail,detail_inner_w)
        # Reserve room for sub-step + full wrapped project path when a project is known.
        extra_sub=single_help_h+round(2*dpi) if self._initial_path else 0
        detail_lines_h=max(single_help_h*2,min(single_help_h*4,sample_detail_h+extra_sub+round(4*dpi)))
        detail_box_h=detail_lines_h+round(16*dpi)

        _,brand_h=measure_text(fonts['brand'],'Corporium',content_w)
        _,sub_h=measure_text(fonts['sub'],'Field Linguistics Corpus Studio',content_w)
        _,stage_h=measure_text(fonts['stage'],STAGES[0][self.english],content_w)
        _,meta_h=measure_text(fonts['meta'],'0 / 7',content_w)

        header_h=brand_h+round(3*dpi)+sub_h
        bar_h=max(round(5*dpi),5)
        height=int(
            pad_y+header_h+round(16*dpi)+1+round(18*dpi)
            +stage_h+round(12*dpi)+bar_h+round(10*dpi)+meta_h+round(16*dpi)
            +detail_box_h+pad_y
        )
        if work_area.bottom>work_area.top:
            height=min(height,work_area.bottom-work_area.top-round(24*dpi))

        x=max(work_area.left,work_area.left+(work_area.right-work_area.left-width)//2)
        y=max(work_area.top,work_area.top+(work_area.bottom-work_area.top-height)//2)

        min_btn_size=round(28*dpi)
        min_btn_rect=(width-round(14*dpi)-min_btn_size,round(14*dpi),width-round(14*dpi),round(14*dpi)+min_btn_size)

        # Animation state owned exclusively by this UI thread.
        t0=time.perf_counter()
        state={
            'displayed':0.0,'target':max(0.0,getattr(self,'_ratio',0.0)),
            'stage_num':self.number,'stage_text':STAGES[self.number-1][self.english],
            'stage_at':t0,'detail':self.detail,
            'alpha':255 if self.reduced_motion else 0,
            'closing':False,'close_at':0.0,
            'hover_min':False,'press_min':False,'tracking':False,
            'last_tick':t0,'dwm_rounded':False,
        }

        version_text=(f'{APP_VERSION} · DEV' if self.dev else APP_VERSION) if APP_VERSION else ('DEV' if self.dev else '')
        subtitle_text='Field Linguistics Corpus Studio' if self.english else '田野语言学语料库工作台'
        default_detail='Corporium is starting. This window will close when the page is ready.' if self.english else 'Corporium 已启动，页面准备好后会自动打开。'

        def ease_out_cubic(p):
            p=max(0.0,min(1.0,p));return 1.0-(1.0-p)**3

        def blend_rgb(a,b,t):
            t=max(0.0,min(1.0,t))
            return (round(a[0]+(b[0]-a[0])*t),round(a[1]+(b[1]-a[1])*t),round(a[2]+(b[2]-a[2])*t))

        def in_min_btn(px,py):
            return min_btn_rect[0]<=px<=min_btn_rect[2] and min_btn_rect[1]<=py<=min_btn_rect[3]

        def render(hdc,w,h):
            now=time.perf_counter()
            elapsed=now-t0
            mem_dc=gdi.CreateCompatibleDC(hdc)
            bmi=_BitmapInfo()
            bmi.bmiHeader.biSize=ctypes.sizeof(_BitmapInfoHeader)
            bmi.bmiHeader.biWidth=w;bmi.bmiHeader.biHeight=-h
            bmi.bmiHeader.biPlanes=1;bmi.bmiHeader.biBitCount=32
            bits=ctypes.c_void_p()
            bmp=gdi.CreateDIBSection(mem_dc,ctypes.byref(bmi),0,ctypes.byref(bits),None,0)
            old_bmp=gdi.SelectObject(mem_dc,bmp)

            if gp.dll:
                gfx=ctypes.c_void_p()
                gp.dll.GdipCreateFromHDC(mem_dc,ctypes.byref(gfx))
                gp.dll.GdipSetSmoothingMode(gfx,4)        # HighQuality
                gp.dll.GdipSetInterpolationMode(gfx,7)    # HighQualityBicubic
                gp.dll.GdipSetPixelOffsetMode(gfx,4)      # Half

                # 1. Right Content Surface (subtle vertical archival wash)
                gp.fill_line_grad(
                    gfx,0.0,0.0,float(w),float(h),(0.0,0.0),(0.0,float(h)),
                    _argb(255,*palette['surface_top']),_argb(255,*palette['surface_bottom'])
                )

                # 2. Left Brand Spine (matches Studio activity rail; clip glow cleanly inside spine!)
                gp.dll.GdipSetClipRect(gfx,0.0,0.0,float(spine_w),float(h),0)
                gp.fill_line_grad(
                    gfx,0.0,0.0,float(spine_w),float(h),(0.0,0.0),(0.0,float(h)),
                    _argb(255,*palette['spine_top']),_argb(255,*palette['spine_bottom'])
                )

                # Ambient breathing radial glow behind the emblem
                breath=0.0 if self.reduced_motion else math.sin(elapsed*1.65)
                glow_alpha=round((50 if normalize_theme(self.style.get('theme'))=='dawoid' else 58)+breath*12)
                cx=spine_w*0.5;cy=h*0.40
                rx=spine_w*(0.62+breath*0.03);ry=rx*1.08
                gp.fill_radial_glow(
                    gfx,cx,cy,rx,ry,
                    _argb(max(0,min(255,glow_alpha)),*palette['spine_glow']),
                    _argb(0,*palette['spine_glow'])
                )

                # Subtle concentric hairline halo ring around emblem badge
                ring_r=round(39*dpi*min(ui_scale,1.15))+breath*1.5*dpi
                ring_pen=ctypes.c_void_p()
                ring_a=round(24+breath*7)
                gp.dll.GdipCreatePen1(_argb(ring_a,*palette['wave_rgb']),max(1.0,1.0*dpi),2,ctypes.byref(ring_pen))
                gp.dll.GdipDrawEllipse(gfx,ring_pen,cx-ring_r,cy-ring_r,ring_r*2.0,ring_r*2.0)
                gp.dll.GdipDeletePen(ring_pen)

                # Frosted emblem badge + Corporium Open-Book C mark
                box_s=round(56*dpi*min(ui_scale,1.15))
                bx=cx-box_s*0.5;by=cy-box_s*0.5;br=13.0*dpi
                badge_brush=ctypes.c_void_p()
                gp.dll.GdipCreateSolidFill(_argb(palette['badge_bg'][3],*palette['badge_bg'][:3]),ctypes.byref(badge_brush))
                gp.fill_round_rect(gfx,bx,by,float(box_s),float(box_s),br,badge_brush)
                gp.dll.GdipDeleteBrush(badge_brush)
                gp.stroke_round_rect(gfx,bx,by,float(box_s),float(box_s),br,_argb(palette['badge_border'][3],*palette['badge_border'][:3]),max(1.0,1.0*dpi))

                if brand_img.value:
                    ms=box_s*0.68
                    gp.draw_tinted_image(gfx,brand_img,cx-ms*0.5,cy-ms*0.5,ms,ms,palette['mark_rgb'],0.97)

                # Quiet 5-bar micro acoustic waveform motif at bottom of spine
                bar_count=5;bw=max(2.0,2.4*dpi);bgap=4.6*dpi
                total_bw=bar_count*bw+(bar_count-1)*bgap
                wx0=cx-total_bw*0.5;wcy=h-round(32*dpi)
                base_hs=(7.0,13.0,18.0,11.5,6.5)
                wave_brush=ctypes.c_void_p()
                gp.dll.GdipCreateSolidFill(_argb(66,*palette['wave_rgb']),ctypes.byref(wave_brush))
                for i,bh in enumerate(base_hs):
                    mod=0.0 if self.reduced_motion else math.sin(elapsed*2.5+i*0.85)*2.4
                    hh=max(4.0,(bh+mod)*dpi)
                    gp.fill_round_rect(gfx,wx0+i*(bw+bgap),wcy-hh*0.5,bw,hh,bw*0.5,wave_brush)
                gp.dll.GdipDeleteBrush(wave_brush)
                gp.dll.GdipResetClip(gfx)

                # Spine right hairline edge
                edge_pen=ctypes.c_void_p()
                gp.dll.GdipCreatePen1(_argb(palette['spine_edge'][3],*palette['spine_edge'][:3]),1.0,2,ctypes.byref(edge_pen))
                gp.dll.GdipDrawLine(gfx,edge_pen,float(spine_w)-0.5,0.0,float(spine_w)-0.5,float(h))
                gp.dll.GdipDeletePen(edge_pen)

                # 3. Minimize Ghost Button (top-right, no Close button during migration)
                mx1,my1,mx2,my2=min_btn_rect
                if state['hover_min'] or state['press_min']:
                    mcol=palette['min_press'] if state['press_min'] else palette['min_hover']
                    mb=ctypes.c_void_p()
                    gp.dll.GdipCreateSolidFill(_argb(255,*mcol),ctypes.byref(mb))
                    gp.fill_round_rect(gfx,float(mx1),float(my1),float(mx2-mx1),float(my2-my1),6.0*dpi,mb)
                    gp.dll.GdipDeleteBrush(mb)
                dash_rgb=palette['min_ink_hover'] if state['hover_min'] else palette['min_ink']
                dash_pen=ctypes.c_void_p()
                gp.dll.GdipCreatePen1(_argb(255,*dash_rgb),max(1.3,1.5*dpi),2,ctypes.byref(dash_pen))
                dcx=(mx1+mx2)*0.5;dcy=(my1+my2)*0.5+1.0*dpi;dhw=5.0*dpi
                gp.dll.GdipDrawLine(gfx,dash_pen,dcx-dhw,dcy,dcx+dhw,dcy)
                gp.dll.GdipDeletePen(dash_pen)

                # 4. Version Pill next to Corporium wordmark
                rx0=spine_w+pad_x
                brand_w,_=measure_text(fonts['brand'],'Corporium',content_w)
                if version_text:
                    vw,vh=measure_text(fonts['badge'],version_text,content_w)
                    px_pill=rx0+brand_w+round(10*dpi)
                    pw_pill=vw+round(14*dpi);ph_pill=vh+round(6*dpi)
                    py_pill=pad_y+round((brand_h-ph_pill)*0.54)
                    if px_pill+pw_pill<mx1-round(8*dpi):
                        pb=ctypes.c_void_p()
                        gp.dll.GdipCreateSolidFill(_argb(255,*palette['pill_bg']),ctypes.byref(pb))
                        gp.fill_round_rect(gfx,float(px_pill),float(py_pill),float(pw_pill),float(ph_pill),ph_pill*0.5,pb)
                        gp.dll.GdipDeleteBrush(pb)
                        state['_pill_rect']=(px_pill,py_pill,px_pill+pw_pill,py_pill+ph_pill)
                    else:
                        state['_pill_rect']=None
                else:
                    state['_pill_rect']=None

                # 5. Soft Horizontal Divider below Brand Header
                div_y=pad_y+header_h+round(16*dpi)
                div_pen=ctypes.c_void_p()
                gp.dll.GdipCreatePen1(_argb(255,*palette['divider']),1.0,2,ctypes.byref(div_pen))
                gp.dll.GdipDrawLine(gfx,div_pen,float(rx0),float(div_y)+0.5,float(w-pad_x),float(div_y)+0.5)
                gp.dll.GdipDeletePen(div_pen)

                # 6. Sleek Rounded Progress Rail + Liquid Fill + Restrained Specular Shimmer
                stage_y=div_y+round(18*dpi)
                bar_y=stage_y+stage_h+round(12*dpi)
                bar_w=float(content_w);bar_r=bar_h*0.5
                tb=ctypes.c_void_p()
                gp.dll.GdipCreateSolidFill(_argb(255,*palette['track']),ctypes.byref(tb))
                gp.fill_round_rect(gfx,float(rx0),float(bar_y),bar_w,float(bar_h),bar_r,tb)
                gp.dll.GdipDeleteBrush(tb)

                ratio=max(0.0,min(1.0,state['displayed']))
                # Show a tiny honest seed nub (4%) at phase 1 so active startup reads alive immediately.
                vis_ratio=max(0.04,ratio) if not state['closing'] else ratio
                fill_w=max(float(bar_h),bar_w*vis_ratio)
                clip_path=gp.round_rect_path(float(rx0),float(bar_y),bar_w,float(bar_h),bar_r)
                gp.dll.GdipSetClipPath(gfx,clip_path,0)
                gp.fill_line_grad(
                    gfx,float(rx0),float(bar_y),fill_w,float(bar_h),
                    (float(rx0),float(bar_y)),(float(rx0)+fill_w,float(bar_y)),
                    _argb(255,*palette['fill_start']),_argb(255,*palette['fill_end']),
                    radius=bar_r
                )
                # Restrained light sweep strictly inside the filled bar (every 2.1s with calm pause)
                if not self.reduced_motion and not state['closing']:
                    cycle=(elapsed%2.2)/1.45
                    if 0.0<=cycle<=1.0:
                        fill_clip=gp.round_rect_path(float(rx0),float(bar_y),fill_w,float(bar_h),bar_r)
                        gp.dll.GdipSetClipPath(gfx,fill_clip,0)
                        sweep_w=max(42.0*dpi,fill_w*0.42)
                        sx=float(rx0)-sweep_w+(fill_w+sweep_w*1.15)*ease_out_cubic(cycle)
                        mid=sx+sweep_w*0.5
                        c0=_argb(0,*palette['shimmer'][:3])
                        c1=_argb(palette['shimmer'][3],*palette['shimmer'][:3])
                        gp.fill_line_grad(gfx,sx,float(bar_y),sweep_w*0.5,float(bar_h),(sx,float(bar_y)),(mid,float(bar_y)),c0,c1)
                        gp.fill_line_grad(gfx,mid,float(bar_y),sweep_w*0.5,float(bar_h),(mid,float(bar_y)),(sx+sweep_w,float(bar_y)),c1,c0)
                        gp.dll.GdipDeletePath(fill_clip)
                gp.dll.GdipResetClip(gfx)
                gp.dll.GdipDeletePath(clip_path)

                # 7. Seven Micro Phase Pips (right-aligned beside phase counter)
                meta_y=bar_y+bar_h+round(10*dpi)
                pip_d=max(4.5,5.0*dpi);pip_gap=5.5*dpi
                pips_total_w=len(STAGES)*pip_d+(len(STAGES)-1)*pip_gap
                px_start=float(w-pad_x)-pips_total_w
                py_center=meta_y+meta_h*0.5
                cur_idx=len(STAGES) if state['closing'] else (state['stage_num']-1)
                for idx in range(len(STAGES)):
                    pcx=px_start+idx*(pip_d+pip_gap)+pip_d*0.5
                    if idx<cur_idx:
                        b=ctypes.c_void_p();gp.dll.GdipCreateSolidFill(_argb(255,*palette['pip_done']),ctypes.byref(b))
                        gp.dll.GdipFillEllipse(gfx,b,pcx-pip_d*0.5,py_center-pip_d*0.5,pip_d,pip_d);gp.dll.GdipDeleteBrush(b)
                    elif idx==cur_idx:
                        pulse=0.5 if self.reduced_motion else (0.5+0.5*math.sin(elapsed*3.4))
                        hr=pip_d*(0.92+pulse*0.48)
                        hb=ctypes.c_void_p();gp.dll.GdipCreateSolidFill(_argb(round(58+pulse*42),*palette['pip_halo']),ctypes.byref(hb))
                        gp.dll.GdipFillEllipse(gfx,hb,pcx-hr,py_center-hr,hr*2.0,hr*2.0);gp.dll.GdipDeleteBrush(hb)
                        b=ctypes.c_void_p();gp.dll.GdipCreateSolidFill(_argb(255,*palette['pip_done']),ctypes.byref(b))
                        gp.dll.GdipFillEllipse(gfx,b,pcx-pip_d*0.5,py_center-pip_d*0.5,pip_d,pip_d);gp.dll.GdipDeleteBrush(b)
                    else:
                        b=ctypes.c_void_p();gp.dll.GdipCreateSolidFill(_argb(255,*palette['pip_idle']),ctypes.byref(b))
                        gp.dll.GdipFillEllipse(gfx,b,pcx-pip_d*0.5,py_center-pip_d*0.5,pip_d,pip_d);gp.dll.GdipDeleteBrush(b)

                # 8. Quiet Inset Detail Box (preserves full wrapped project path!)
                detail_y=meta_y+meta_h+round(14*dpi)
                detail_h=max(detail_box_h,h-pad_y-detail_y)
                db=ctypes.c_void_p();gp.dll.GdipCreateSolidFill(_argb(255,*palette['detail_bg']),ctypes.byref(db))
                gp.fill_round_rect(gfx,float(rx0),float(detail_y),bar_w,float(detail_h),8.0*dpi,db)
                gp.dll.GdipDeleteBrush(db)
                gp.stroke_round_rect(gfx,float(rx0),float(detail_y),bar_w,float(detail_h),8.0*dpi,_argb(255,*palette['detail_border']),1.0)

                # 9. Crisp 1px Outer Card Border (only on content side so dark spine edges stay seamless)
                outer_r=8.0*dpi if state['dwm_rounded'] else 0.0
                gp.dll.GdipSetClipRect(gfx,float(spine_w),0.0,float(w-spine_w),float(h),0)
                if outer_r>0:
                    gp.stroke_round_rect(gfx,0.5,0.5,float(w)-1.0,float(h)-1.0,outer_r,_argb(190,*palette['border']),1.0)
                else:
                    bpen=ctypes.c_void_p();gp.dll.GdipCreatePen1(_argb(255,*palette['border']),1.0,2,ctypes.byref(bpen))
                    gp.dll.GdipDrawLine(gfx,bpen,float(spine_w),0.5,float(w)-0.5,0.5)
                    gp.dll.GdipDrawLine(gfx,bpen,float(w)-0.5,0.5,float(w)-0.5,float(h)-0.5)
                    gp.dll.GdipDrawLine(gfx,bpen,float(w)-0.5,float(h)-0.5,float(spine_w),float(h)-0.5)
                    gp.dll.GdipDeletePen(bpen)
                gp.dll.GdipResetClip(gfx)

                gp.dll.GdipDeleteGraphics(gfx)

            # 10. Crisp ClearType GDI Typography (full CJK/Latin font linking + Junicode wordmark)
            gdi.SetBkMode(mem_dc,1)  # TRANSPARENT
            rx0=spine_w+pad_x;rx1=w-pad_x
            div_y=pad_y+header_h+round(16*dpi)
            stage_y=div_y+round(18*dpi)
            bar_y=stage_y+stage_h+round(12*dpi)
            meta_y=bar_y+bar_h+round(10*dpi)
            detail_y=meta_y+meta_h+round(14*dpi)
            detail_h=max(detail_box_h,h-pad_y-detail_y)

            def draw_txt(font_key,text,rgb,rect,flags=0x20|0x800):
                old_f=gdi.SelectObject(mem_dc,fonts[font_key])
                gdi.SetTextColor(mem_dc,_bgr(*rgb))
                rc=W.RECT(*rect)
                user.DrawTextW(mem_dc,text,-1,ctypes.byref(rc),flags)
                gdi.SelectObject(mem_dc,old_f)

            draw_txt('brand','Corporium',palette['brand'],(rx0,pad_y,rx1-min_btn_size,pad_y+brand_h+4))
            if state.get('_pill_rect') and version_text:
                pr=state['_pill_rect']
                draw_txt('badge',version_text,palette['pill_ink'],pr,0x1|0x4|0x20|0x800)  # CENTER|VCENTER|SINGLELINE|NOPREFIX
            draw_txt('sub',subtitle_text,palette['muted'],(rx0,pad_y+brand_h+round(3*dpi),rx1,div_y-round(4*dpi)),0x20|0x800|0x8000)

            # Stage title with restrained vertical fade-glide on phase change
            t_stage=1.0 if self.reduced_motion else min(1.0,(now-state['stage_at'])/0.18)
            k=ease_out_cubic(t_stage)
            slide_y=round((1.0-k)*5.0*dpi)
            stage_rgb=blend_rgb(palette['surface_top'],palette['ink'],0.25+0.75*k)
            draw_txt('stage',state['stage_text'],stage_rgb,(rx0,stage_y+slide_y,rx1,stage_y+stage_h+slide_y+4),0x20|0x800|0x8000)

            n=state['stage_num'];total=len(STAGES);done_n=total if state['closing'] else (n-1)
            meta_text=(f'{done_n} of {total} phases completed · {total-done_n} remaining' if self.english
                       else f'已完成 {done_n}/{total} 个阶段 · 剩余 {total-done_n} 个阶段')
            pips_reserve=round(len(STAGES)*(5.0*dpi+5.5*dpi)+10*dpi)
            draw_txt('meta',meta_text,palette['muted'],(rx0,meta_y,max(rx0+40,rx1-pips_reserve),meta_y+meta_h+4),0x20|0x800|0x8000)

            # Full project path / sub-step message (always preserves full path cleanly!)
            raw_detail=state['detail'].strip()
            proj_path=(state.get('project_path') or self._initial_path or '').strip()
            if raw_detail and proj_path and raw_detail!=proj_path and not (':' in raw_detail[:3] or raw_detail.startswith('\\\\')):
                detail_msg=raw_detail+'\n'+proj_path
            else:
                detail_msg=raw_detail or proj_path or default_detail
            dpad_x=round(11*dpi);dpad_y=round(8*dpi)
            draw_txt('detail',detail_msg,palette['muted'],
                     (rx0+dpad_x,detail_y+dpad_y,rx1-dpad_x,detail_y+detail_h-dpad_y),
                     0x10|0x2000|0x800)  # WORDBREAK|EDITCONTROL|NOPREFIX

            gdi.BitBlt(hdc,0,0,w,h,mem_dc,0,0,0x00CC0020)
            gdi.SelectObject(mem_dc,old_bmp);gdi.DeleteObject(bmp);gdi.DeleteDC(mem_dc)

        def sync_stage():
            n=self.number
            new_text=STAGES[n-1][self.english]
            if new_text!=state['stage_text']:
                state['stage_text']=new_text;state['stage_num']=n;state['stage_at']=time.perf_counter()
            else:
                state['stage_num']=n
            state['detail']=self.detail
            if self.detail and (':' in self.detail[:3] or self.detail.startswith('\\\\')):
                state['project_path']=self.detail
            state['target']=max(state['target'],getattr(self,'_ratio',(n-1)/len(STAGES)))
            if self.reduced_motion:state['displayed']=state['target']
            user.InvalidateRect(self.hwnd,None,False)

        @proc_type
        def procedure(hwnd,msg,wp,lp):
            if msg==0x0014:return 1  # WM_ERASEBKGND
            if msg==0x000F:  # WM_PAINT
                ps=_PaintStruct()
                hdc=user.BeginPaint(hwnd,ctypes.byref(ps))
                rc=W.RECT();user.GetClientRect(hwnd,ctypes.byref(rc))
                if rc.right>0 and rc.bottom>0:render(hdc,rc.right,rc.bottom)
                user.EndPaint(hwnd,ctypes.byref(ps))
                return 0
            if msg==0x0113:  # WM_TIMER
                now=time.perf_counter()
                dt=max(0.001,min(0.06,now-state['last_tick']))
                state['last_tick']=now
                if not state['closing']:
                    if state['alpha']<255:
                        p=ease_out_cubic((now-t0)/0.14)
                        state['alpha']=min(255,round(255*p))
                        user.SetLayeredWindowAttributes(hwnd,0,state['alpha'],2)
                    diff=state['target']-state['displayed']
                    if abs(diff)>0.001:
                        state['displayed']+=diff*min(1.0,dt*10.5)
                    else:
                        state['displayed']=state['target']
                else:
                    p=(now-state['close_at'])/0.13
                    state['displayed']+=((1.0-state['displayed'])*min(1.0,dt*22.0))
                    if p>=1.0:
                        user.DestroyWindow(hwnd);return 0
                    alpha=max(0,round(255*(1.0-ease_out_cubic(p))))
                    user.SetLayeredWindowAttributes(hwnd,0,alpha,2)
                user.InvalidateRect(hwnd,None,False)
                return 0
            if msg==0x0084:  # WM_NCHITTEST
                sx=ctypes.c_short(lp&0xFFFF).value;sy=ctypes.c_short((lp>>16)&0xFFFF).value
                pt=W.POINT(sx,sy);user.ScreenToClient(hwnd,ctypes.byref(pt))
                if in_min_btn(pt.x,pt.y):return 1  # HTCLIENT
                return 2  # HTCAPTION (drag anywhere on splash card)
            if msg==0x0200:  # WM_MOUSEMOVE
                px=ctypes.c_short(lp&0xFFFF).value;py=ctypes.c_short((lp>>16)&0xFFFF).value
                hovered=in_min_btn(px,py)
                if hovered and not state['tracking']:
                    tme=_TrackMouseEvent(ctypes.sizeof(_TrackMouseEvent),2,hwnd,0)
                    user.TrackMouseEvent(ctypes.byref(tme));state['tracking']=True
                if hovered!=state['hover_min']:
                    state['hover_min']=hovered;user.InvalidateRect(hwnd,None,False)
                return 0
            if msg==0x02A3:  # WM_MOUSELEAVE
                state['tracking']=False
                if state['hover_min'] or state['press_min']:
                    state['hover_min']=False;state['press_min']=False;user.InvalidateRect(hwnd,None,False)
                return 0
            if msg==0x0201:  # WM_LBUTTONDOWN
                px=ctypes.c_short(lp&0xFFFF).value;py=ctypes.c_short((lp>>16)&0xFFFF).value
                if in_min_btn(px,py):
                    state['press_min']=True;user.SetCapture(hwnd);user.InvalidateRect(hwnd,None,False)
                return 0
            if msg==0x0202:  # WM_LBUTTONUP
                if state['press_min']:
                    px=ctypes.c_short(lp&0xFFFF).value;py=ctypes.c_short((lp>>16)&0xFFFF).value
                    state['press_min']=False;user.ReleaseCapture();user.InvalidateRect(hwnd,None,False)
                    if in_min_btn(px,py):user.ShowWindow(hwnd,6)  # SW_MINIMIZE
                return 0
            if msg==0x8001:sync_stage();return 0
            if msg==0x8002:
                if self.smoke or self.reduced_motion or getattr(self,'_finish_state','ready')!='ready':
                    user.DestroyWindow(hwnd)
                elif not state['closing']:
                    state['closing']=True;state['close_at']=time.perf_counter();state['target']=1.0
                return 0
            if msg==0x0010:return 0  # Do not interrupt a project migration.
            if msg==0x0002:
                user.KillTimer(hwnd,1);user.PostQuitMessage(0);return 0
            return user.DefWindowProcW(hwnd,msg,wp,lp)

        instance=self.kernel.GetModuleHandleW(None)
        name=f'CorporiumStartup{os.getpid()}_{id(self)}'
        cursor=user.LoadCursorW(None,ctypes.cast(ctypes.c_void_p(32512),W.LPCWSTR))
        wc=Class(0x00020000,procedure,0,0,instance,app_icon,cursor,None,None,name)  # CS_DROPSHADOW
        if not user.RegisterClassW(ctypes.byref(wc)):raise ctypes.WinError(ctypes.get_last_error())
        style=0x80000000|0x00020000|0x00080000|0x02000000|0x04000000  # WS_POPUP|WS_MINIMIZEBOX|WS_SYSMENU|CLIP
        ex_style=0x00040000|0x00080000  # WS_EX_APPWINDOW|WS_EX_LAYERED
        self.hwnd=user.CreateWindowExW(ex_style,name,self.splash_title,style,x,y,width,height,None,None,instance,None)
        if not self.hwnd:raise ctypes.WinError(ctypes.get_last_error())
        if app_icon:
            user.SendMessageW(self.hwnd,0x0080,0,app_icon)  # WM_SETICON ICON_SMALL
            user.SendMessageW(self.hwnd,0x0080,1,app_icon)  # WM_SETICON ICON_BIG
        user.EnableMenuItem(user.GetSystemMenu(self.hwnd,False),0xF060,1)
        if dwm:
            try:
                dwm.DwmSetWindowAttribute.argtypes=(W.HWND,W.DWORD,ctypes.c_void_p,W.DWORD)
                dwm.DwmSetWindowAttribute.restype=ctypes.c_long
                corner=ctypes.c_int(2)  # DWMWCP_ROUND (Windows 11 native rounded corners + shadow)
                if dwm.DwmSetWindowAttribute(self.hwnd,33,ctypes.byref(corner),ctypes.sizeof(corner))==0:
                    state['dwm_rounded']=True
                else:
                    dwm.DwmExtendFrameIntoClientArea.argtypes=(W.HWND,ctypes.POINTER(_Margins))
                    dwm.DwmExtendFrameIntoClientArea.restype=ctypes.c_long
                    m=_Margins(1,1,1,1);dwm.DwmExtendFrameIntoClientArea(self.hwnd,ctypes.byref(m))
            except (AttributeError,OSError):pass
        user.SetLayeredWindowAttributes(self.hwnd,0,state['alpha'],2)
        if not self.reduced_motion:
            user.SetTimer(self.hwnd,1,16,None)
        user.ShowWindow(self.hwnd,5);user.UpdateWindow(self.hwnd)
        self.events.append(dict(stage='visible',ms=round((time.perf_counter()-self.started)*1000)))
        self.ready.set()
        message=W.MSG()
        try:
            while user.GetMessageW(ctypes.byref(message),None,0,0)>0:
                user.TranslateMessage(ctypes.byref(message));user.DispatchMessageW(ctypes.byref(message))
        finally:
            for font in fonts.values():gdi.DeleteObject(font)
            if brand_img.value and gp.dll:gp.dll.GdipDisposeImage(brand_img)
            gp.shutdown()
            if app_icon:user.DestroyIcon(app_icon)
            for fpath in private_fonts:gdi.RemoveFontResourceExW(fpath,0x10,None)
            user.UnregisterClassW(name,instance)
            self.hwnd=None
            user.SetThreadDpiAwarenessContext(previous_dpi)


def begin(argv):
    if sys.platform!='win32' or '--self-test' in argv:return None
    return Startup(argv)

def launch(argv):
    """Start the feedback window before importing the desktop and database code."""
    startup = begin(argv)
    try:
        from corporium import desktop
    except Exception as exc:
        if startup:
            startup.finish('failed')
            startup.release()
            prefix = 'Corporium could not start: ' if startup.english else 'Corporium 启动失败：'
            ctypes.windll.user32.MessageBoxW(None, prefix + str(exc), 'Corporium', 0x10)
        raise
    desktop.run(startup)
