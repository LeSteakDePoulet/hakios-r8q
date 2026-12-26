// libr8q_smooth.dylib — Portable iOS 27 SpringBoard smoothness optimizations
// Adapted from danstronics/ios27-s9plus-exynos (s9sb.m + cache-patches concepts) for r8q (Snapdragon 865 / Adreno 650).
// Kill switch: /private/var/local/oslog/r8q_smooth.off (empty = all off, or letters: g=glass, w=widgets, c=ccwarm, m=material, l=library)
// Bootloop guard: 2 SpringBoard starts ending within 40s automatically disables on next launch.

#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import <IOSurface/IOSurfaceRef.h>
#import <Accelerate/Accelerate.h>
#import <objc/runtime.h>
#import <objc/message.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <malloc/malloc.h>
#include <math.h>
#include <notify.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static FILE *logf_(void) {
    static FILE *f;
    if (!f) {
        mkdir("/private/var/local/oslog", 0777);
        f = fopen("/private/var/local/oslog/r8q_smooth.log", "w");
        if (f) setlinebuf(f);
        else f = stderr;
    }
    return f;
}
#define LOGF logf_()

static void after(double s, dispatch_block_t b) {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(s * NSEC_PER_SEC)), dispatch_get_main_queue(), b);
}

static BOOL hook(Class k, const char *n, void *f, void *o) {
    if (!k) return NO;
    Method m = class_getInstanceMethod(k, sel_registerName(n));
    if (!m) {
        fprintf(LOGF, "r8q_smooth: no -[%s %s]\n", class_getName(k), n);
        return NO;
    }
    *(IMP *)o = method_getImplementation(m);
    method_setImplementation(m, (IMP)f);
    return YES;
}

// ---------------------------------------------------------------------------
// 1. Control Center Liquid Glass caching
//    UIKit drops & rebuilds all 24 CC buttons' glass (~5ms each) on every pull
//    for a private trait change that doesn't change how they look.
// ---------------------------------------------------------------------------
static BOOL off_g, off_w, off_m, off_l;
static int cc_depth;
static unsigned cc_skipped, cc_done;
static char kCCBuilt;
static Class CCW;
static NSInteger ccGen = 1;

static void (*o_tc)(void *, SEL, void **);
static void (*o_ub)(id, SEL);

@interface UITraitCollection (iOS17)
- (NSSet *)changedTraitsFromTraitCollection:(UITraitCollection *)tc;
@end

static id safe_obj(void *p) {
    return p && !((uintptr_t)p & 7) && ((uintptr_t)p >> 32) && malloc_size(p) ? (__bridge id)p : nil;
}

static void n_tc(void *s, SEL c, void **x) {
    if (!off_g && NSThread.isMainThread &&
        [((__bridge UIView *)s).window isKindOfClass:CCW] &&
        [objc_getAssociatedObject((__bridge id)s, &kCCBuilt) integerValue] == ccGen) {
        id u = safe_obj(x[0]), w = safe_obj(x[1]);
        if ([u isKindOfClass:UITraitCollection.class] &&
            [w isKindOfClass:UITraitCollection.class] &&
            ![w changedTraitsFromTraitCollection:u].count) {
            cc_depth++;
            o_tc(s, c, x);
            cc_depth--;
            return;
        }
    }
    int d = cc_depth;
    cc_depth = 0;
    o_tc(s, c, x);
    cc_depth = d;
}

static void n_ub(id s, SEL c) {
    if (cc_depth) {
        cc_skipped++;
        return;
    }
    o_ub(s, c);
    cc_done++;
    if (NSThread.isMainThread && [((UIView *)s).window isKindOfClass:CCW]) {
        objc_setAssociatedObject(s, &kCCBuilt, @(ccGen), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
}

// ---------------------------------------------------------------------------
// 2. Disable 60 Hz gyroscope parallax
// ---------------------------------------------------------------------------
static BOOL (*o_gen)(id, SEL);
static BOOL n_gen(id s, SEL c) { return NO; }

// ---------------------------------------------------------------------------
// 3. Clock icon 1 Hz tick (instead of 60 Hz sweeping second hand)
// ---------------------------------------------------------------------------
static BOOL (*o_sweep)(id, SEL);
static BOOL n_sweep(id s, SEL c) { return NO; }

// ---------------------------------------------------------------------------
// 4. Home Screen Today/Widget page kept built & pre-warmed
// ---------------------------------------------------------------------------
static char kHome;
static __weak UIViewController *HomePage;

static BOOL athome(UIResponder *v) {
    UIViewController *h = HomePage;
    if (!h) return NO;
    if (objc_getAssociatedObject(v, &kHome)) return YES;
    for (UIResponder *x = v; x;
         x = [x isKindOfClass:UIViewController.class] && ((UIViewController *)x).parentViewController
                 ? ((UIViewController *)x).parentViewController
                 : x.nextResponder) {
        if (x == h) {
            objc_setAssociatedObject(v, &kHome, @1, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            return YES;
        }
    }
    return NO;
}

static void (*o_vis)(id, SEL, long long);
static void n_vis(id s, SEL c, long long v) {
    static char kLoc;
    if (v && !off_w) {
        NSNumber *t = objc_getAssociatedObject(s, &kLoc);
        if (!t) {
            id l = [s respondsToSelector:sel_registerName("iconLocation")]
                       ? ((id (*)(id, SEL))objc_msgSend)(s, sel_registerName("iconLocation"))
                       : nil;
            if (l) {
                t = @([l isKindOfClass:NSString.class] && [l isEqualToString:@"SBIconLocationTodayView"]);
                objc_setAssociatedObject(s, &kLoc, t, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            }
        }
        if (t.boolValue && athome(s)) v = 0;
    }
    o_vis(s, c, v);
}

static BOOL lent;
static BOOL (*o_fv)(id, SEL);
static BOOL n_fv(id s, SEL c) {
    if (o_fv(s, c)) return YES;
    if (off_w || lent || ![s respondsToSelector:sel_registerName("iconLocation")]) return NO;
    id l = ((id (*)(id, SEL))objc_msgSend)(s, sel_registerName("iconLocation"));
    return [l isKindOfClass:NSString.class] && [l isEqualToString:@"SBIconLocationTodayView"] && athome(s);
}

static void (*o_added)(id, SEL, id, id);
static void n_added(UIViewController *s, SEL c, id list, UIView *icon) {
    o_added(s, c, list, icon);
    SEL q = sel_registerName("customIconImageViewController");
    SEL i = sel_registerName("_insertIconImageView:");
    UIViewController *w = [icon respondsToSelector:q] ? ((id (*)(id, SEL))objc_msgSend)(icon, q) : nil;
    UIView *v = w.viewIfLoaded;
    if (v && s.isViewLoaded && v.superview == s.view && ![v isDescendantOfView:icon] && [icon respondsToSelector:i]) {
        ((void (*)(id, SEL, id))objc_msgSend)(icon, i, v);
        [icon setNeedsLayout];
    }
}

typedef id (*NewTodayFn)(id, SEL, id, id, id, long) __attribute__((ns_returns_retained));
static NewTodayFn o_new;

static BOOL seen_vc(UIViewController *c) {
    UIWindow *w = c.view.window;
    return w && CGRectIntersectsRect(CGRectInset([c.view convertRect:c.view.bounds toView:nil], 20, 20), w.bounds);
}

static void warm_today(UIViewController *c) {
    if (off_w || !c.isViewLoaded || !c.view.window || seen_vc(c) || UIApplication.sharedApplication.isIgnoringInteractionEvents) return;
    double t = CACurrentMediaTime();
    [c beginAppearanceTransition:YES animated:NO];
    [c.view layoutIfNeeded];
    [c endAppearanceTransition];
    fprintf(LOGF, "r8q_smooth: today widget page warmed in %.0f ms\n", (CACurrentMediaTime() - t) * 1e3);
    after(5, ^{
        if (seen_vc(c)) return;
        [c beginAppearanceTransition:NO animated:NO];
        [c endAppearanceTransition];
    });
}

static void lend_widgets(BOOL on) {
    if (lent == on) return;
    lent = on;
    UIViewController *h = HomePage;
    if (!h.isViewLoaded) return;
    if (!on) {
        after(1.5, ^{
            UIViewController *v = HomePage;
            if (!lent && v) warm_today(v);
        });
        return;
    }
    SEL q = sel_registerName("_updateWidgetViewsWithAnimationUpdateMode:");
    Class k = objc_getClass("SBHWidgetStackViewController");
    for (UIViewController *w in h.childViewControllers) {
        if ([w isKindOfClass:k] && [w respondsToSelector:q]) {
            ((void (*)(id, SEL, long))objc_msgSend)(w, q, 1);
        }
    }
}

static int appear_state(id v) {
    return ((int (*)(id, SEL))objc_msgSend)(v, sel_registerName("_appearState"));
}

static void (*o_wa)(id, SEL, BOOL);
static void (*o_dd)(id, SEL, BOOL);

static void n_wa(UIViewController *s, SEL c, BOOL a) {
    if (HomePage && s != HomePage) {
        for (UIViewController *w in s.childViewControllers) {
            if (appear_state(w) == 2) {
                [w beginAppearanceTransition:NO animated:NO];
                [w endAppearanceTransition];
            }
        }
        lend_widgets(YES);
    }
    o_wa(s, c, a);
}

static void n_dd(id s, SEL c, BOOL a) {
    o_dd(s, c, a);
    if (HomePage && s != HomePage) lend_widgets(NO);
}

static __attribute__((ns_returns_retained)) id n_new(id s, SEL q, id m, id l, id r, long loc) {
    id c = o_new(s, q, m, l, r, loc);
    if (c && loc == 1) {
        HomePage = c;
        __weak UIViewController *k = c;
        after(15, ^{
            UIViewController *v = k;
            if (v) warm_today(v);
        });
    }
    return c;
}

// ---------------------------------------------------------------------------
// 5. Control Center module pre-warming (avoids 600ms hitch on first CC pull)
// ---------------------------------------------------------------------------
static void collect_cc_modules(UIViewController *c, NSMutableArray *a) {
    Class modCls = objc_getClass("CCUIContentModuleContainerViewController");
    for (UIViewController *k in c.childViewControllers) {
        if (modCls && [k isKindOfClass:modCls]) [a addObjectsFromArray:k.childViewControllers];
        else collect_cc_modules(k, a);
    }
}

static void warm_cc_next(NSMutableArray *a, UIWindow *w, double spent) {
    if (!a.count || !w.hidden) {
        fprintf(LOGF, "r8q_smooth: Control Center prewarmed in %.0f ms (%lu left)\n", spent * 1e3, (unsigned long)a.count);
        return;
    }
    UIViewController *k = a.firstObject;
    [a removeObjectAtIndex:0];
    double t = CACurrentMediaTime();
    @try {
        if (appear_state(k) == 0 && k.isViewLoaded) {
            [k beginAppearanceTransition:YES animated:NO];
            [k.view setNeedsLayout];
            [k.view layoutIfNeeded];
            [k endAppearanceTransition];
            [k beginAppearanceTransition:NO animated:NO];
            [k endAppearanceTransition];
        }
    } @catch (NSException *e) {
        fprintf(LOGF, "r8q_smooth: cc module %s exc: %s\n", object_getClassName(k), e.reason.UTF8String);
    }
    double d = CACurrentMediaTime() - t;
    after(0.15, ^{ warm_cc_next(a, w, spent + d); });
}

static void ccready(void) {
    char b[16] = {0};
    int fd = open("/private/var/local/oslog/r8q_smooth.off", O_RDONLY);
    if (fd >= 0) {
        read(fd, b, sizeof(b) - 1);
        close(fd);
        if (!*b || strchr(b, 'c')) return;
    }
    Class ccw = objc_getClass("SBControlCenterWindow");
    if (!ccw) return;
    for (UIScene *s in UIApplication.sharedApplication.connectedScenes) {
        if (![s isKindOfClass:UIWindowScene.class]) continue;
        for (UIWindow *w in ((UIWindowScene *)s).windows) {
            if ([w isKindOfClass:ccw] && w.hidden) {
                NSMutableArray *a = [NSMutableArray new];
                collect_cc_modules(w.rootViewController, a);
                warm_cc_next(a, w, 0);
                return;
            }
        }
    }
}

// ---------------------------------------------------------------------------
// 6. Full-screen MTMaterialLayer blur scale cap (0.25 -> 16x fewer pixels)
// ---------------------------------------------------------------------------
static void (*o_msc)(id, SEL, double);
static void n_msc(CALayer *l, SEL c, double v) {
    if (v > 0.5 && !off_m && l.bounds.size.width >= 350 && l.bounds.size.height >= 680) {
        v = 0.25;
    }
    o_msc(l, c, v);
}

static void setup_materials(void) {
    Class k = objc_getClass("MTMaterialLayer");
    SEL s = sel_registerName("setScale:");
    Method m = k ? class_getInstanceMethod(k, s) : NULL;
    if (!m) {
        fprintf(LOGF, "r8q_smooth: no MTMaterialLayer setScale:\n");
        return;
    }
    o_msc = (void *)method_getImplementation(m);
    if (!class_addMethod(k, s, (IMP)n_msc, method_getTypeEncoding(m))) {
        method_setImplementation(m, (IMP)n_msc);
    }
}

// ---------------------------------------------------------------------------
// 7. App Library / Spotlight settled backdrop snapshot
// ---------------------------------------------------------------------------
static char Kpic, Kgen;
static NSUInteger LbN;
static __weak UIView *LbV;
static int LbS = -1;
static BOOL sbup;

static double num_val(id o, NSString *k, double d) {
    @try {
        id v = [o valueForKey:k];
        return v ? [v doubleValue] : d;
    } @catch (id e) {
        return d;
    }
}

static void thaw_lb(UIView *v) {
    objc_setAssociatedObject(v, &Kgen, @(++LbN), OBJC_ASSOCIATION_RETAIN);
    CALayer *p = objc_getAssociatedObject(v, &Kpic);
    if (p) {
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        [p removeFromSuperlayer];
        [CATransaction commit];
        objc_setAssociatedObject(v, &Kpic, nil, OBJC_ASSOCIATION_RETAIN);
    }
}

static UIView *find_material(UIView *v) {
    Class k = objc_getClass("MTMaterialView");
    for (UIView *s in v.subviews) {
        if ([s isKindOfClass:k]) return s;
    }
    return nil;
}

static id ks_sym(const char *n) {
    void *p = dlsym(RTLD_DEFAULT, n);
    return p ? (__bridge id)*(void **)p : nil;
}

static IOSurfaceRef snap_picture(NSArray *ctx, int w, int h) {
    IOSurfaceRef s = IOSurfaceCreate((__bridge CFDictionaryRef)@{
        (id)kIOSurfaceWidth: @(w),
        (id)kIOSurfaceHeight: @(h),
        (id)kIOSurfaceBytesPerElement: @4,
        (id)kIOSurfacePixelFormat: @(0x42475241)
    });
    if (!s) return NULL;
    int (*snap)(int, CFDictionaryRef) = dlsym(RTLD_DEFAULT, "CARenderServerSnapshot");
    NSMutableDictionary *d = [NSMutableDictionary new];
    id km = ks_sym("kCASnapshotMode"), kmi = ks_sym("kCASnapshotModeIncludeContextList");
    id kcl = ks_sym("kCASnapshotContextList"), kd = ks_sym("kCASnapshotDestination");
    id kdn = ks_sym("kCASnapshotDisplayName"), kfo = ks_sym("kCASnapshotFormatOpaque");
    if (!snap || !km || !kmi || !kcl || !kd || !kdn) {
        CFRelease(s);
        return NULL;
    }
    NSMutableArray *cl = [NSMutableArray new];
    for (NSNumber *c in ctx) [cl addObject:@{@"contextId": c}];
    d[km] = kmi;
    d[kcl] = cl;
    d[kd] = (__bridge id)s;
    d[kdn] = @"LCD";
    if (kfo) d[kfo] = @YES;
    @try {
        snap(0, (__bridge CFDictionaryRef)d);
    } @catch (id e) {
        CFRelease(s);
        return NULL;
    }
    return s;
}

static CGImageRef blur_finish(IOSurfaceRef s, double sigma, double sat, double bri) {
    int w = (int)IOSurfaceGetWidth(s), h = (int)IOSurfaceGetHeight(s);
    size_t row = (size_t)w * 4;
    uint8_t *a = malloc(row * h), *b = malloc(row * h);
    if (!a || !b) { free(a); free(b); return NULL; }
    IOSurfaceLock(s, 1, NULL);
    const uint8_t *q = IOSurfaceGetBaseAddress(s);
    size_t sbpr = IOSurfaceGetBytesPerRow(s);
    for (int y = 0; y < h; y++) memcpy(a + y * row, q + y * sbpr, row);
    IOSurfaceUnlock(s, 1, NULL);
    if (sigma > 0.3) {
        vImage_Buffer A = {a, (vImagePixelCount)h, (vImagePixelCount)w, row};
        vImage_Buffer B = {b, (vImagePixelCount)h, (vImagePixelCount)w, row};
        uint32_t d = (uint32_t)floor(sigma * 3.0 * sqrt(2.0 * M_PI) / 4.0 + 0.5) | 1u;
        vImageBoxConvolve_ARGB8888(&A, &B, NULL, 0, 0, d, d, NULL, kvImageEdgeExtend);
        vImageBoxConvolve_ARGB8888(&B, &A, NULL, 0, 0, d, d, NULL, kvImageEdgeExtend);
        vImageBoxConvolve_ARGB8888(&A, &B, NULL, 0, 0, d, d, NULL, kvImageEdgeExtend);
        uint8_t *t = a; a = b; b = t;
    }
    for (size_t i = 0; i < row * h; i += 4) {
        float B = a[i], G = a[i + 1], R = a[i + 2];
        float l = 0.2126f * R + 0.7152f * G + 0.0722f * B;
        float c[3] = {B, G, R};
        for (int j = 0; j < 3; j++) {
            float v = l + (c[j] - l) * (float)sat + (float)bri * 255.0f;
            a[i + j] = v < 0 ? 0 : (v > 255 ? 255 : (uint8_t)(v + 0.5f));
        }
        a[i + 3] = 255;
    }
    free(b);
    CGColorSpaceRef cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGDataProviderRef p = CGDataProviderCreateWithCFData(
        (__bridge CFDataRef)[NSData dataWithBytesNoCopy:a length:row * h freeWhenDone:YES]);
    CGImageRef im = CGImageCreate(w, h, 8, 32, row, cs,
                                  kCGBitmapByteOrder32Little | kCGImageAlphaNoneSkipFirst,
                                  p, NULL, true, kCGRenderingIntentDefault);
    CGDataProviderRelease(p);
    CGColorSpaceRelease(cs);
    return im;
}

static int lbstate(void) {
    if (!sbup) return 4;
    int r = 0;
    @try {
        for (UIScene *s in UIApplication.sharedApplication.connectedScenes) {
            if (![s isKindOfClass:UIWindowScene.class]) continue;
            for (UIWindow *w in ((UIWindowScene *)s).windows) {
                if (!w.hidden && strstr(object_getClassName(w), "CoverSheet")) r |= 1;
            }
        }
        SEL b = sel_registerName("_accessibilityFrontMostApplication");
        if ([UIApplication.sharedApplication respondsToSelector:b] &&
            ((id (*)(id, SEL))objc_msgSend)(UIApplication.sharedApplication, b)) {
            r |= 2;
        }
    } @catch (id e) {
        return 4;
    }
    return r;
}

static void settle_lb(UIView *v, id gen);
static void moved_lb(UIView *v) {
    LbV = v;
    thaw_lb(v);
    id g = objc_getAssociatedObject(v, &Kgen);
    __weak UIView *w = v;
    after(0.35, ^{
        UIView *s = w;
        if (s) settle_lb(s, g);
    });
}

static void settle_lb(UIView *v, id gen) {
    if (off_l || lbstate()) return;
    UIView *m = find_material(v);
    if (objc_getAssociatedObject(v, &Kgen) != gen || !v.window || !m || UIAccessibilityIsReduceTransparencyEnabled()) return;
    for (UIView *p = v; p; p = p.superview) {
        if (p.hidden || p.alpha < 0.999) return;
    }
    if (num_val(m, @"weighting", 0) < 0.999) return;
    double r = 0, sat = 1, bri = 0;
    for (id f in m.layer.filters) {
        NSString *t = [f valueForKey:@"type"];
        if ([t isEqual:@"gaussianBlur"]) r = num_val(f, @"inputRadius", 0);
        else if ([t isEqual:@"colorSaturate"]) sat = num_val(f, @"inputAmount", 1);
        else if ([t isEqual:@"colorBrightness"]) bri = num_val(f, @"inputAmount", 0);
        else return;
    }
    if (!m.layer.filters.count) return;
    NSMutableArray *ctx = [NSMutableArray new];
    for (UIWindow *w in v.window.windowScene.windows) {
        if (!w.hidden && w.windowLevel < v.window.windowLevel) {
            [ctx addObject:@(((unsigned (*)(id, SEL))objc_msgSend)(w, sel_registerName("_contextId")))];
        }
    }
    if (!ctx.count) return;
    CGRect scr = v.window.screen.bounds;
    double sc = v.window.screen.scale, k = 1.0 / sc;
    int W = (int)ceil(scr.size.width * sc * k), H = (int)ceil(scr.size.height * sc * k);
    __weak UIView *wv = v;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        IOSurfaceRef s = snap_picture(ctx, W, H);
        if (!s) return;
        CGImageRef im = blur_finish(s, r * sc * k, sat, bri);
        CFRelease(s);
        if (!im) return;
        id img = CFBridgingRelease(im);
        dispatch_async(dispatch_get_main_queue(), ^{
            UIView *u = wv;
            if (!u || objc_getAssociatedObject(u, &Kgen) != gen || !u.window || lbstate()) return;
            CALayer *p = [CALayer layer];
            p.contents = img;
            p.opaque = YES;
            p.contentsGravity = kCAGravityResize;
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            p.frame = [u.layer convertRect:CGRectMake(0, 0, W / (sc * k), H / (sc * k)) fromLayer:u.window.layer];
            [u.layer addSublayer:p];
            [CATransaction commit];
            objc_setAssociatedObject(u, &Kpic, p, OBJC_ASSOCIATION_RETAIN);
            fprintf(LOGF, "r8q_smooth: backdrop cached (blur %.1f sat %.2f bri %.3f)\n", r, sat, bri);
        });
    });
}

static void lbtick(void) {
    UIView *v = LbV;
    if (!v) return;
    int n = lbstate();
    if (n == LbS) return;
    LbS = n;
    if (n) thaw_lb(v);
    else moved_lb(v);
}

#define HOOKLB(N, T) \
    static void (*o_##N)(id, SEL, T); \
    static void n_##N(UIView *s, SEL c, T x) { moved_lb(s); o_##N(s, c, x); }
HOOKLB(tp, double)
HOOKLB(sw, double)
HOOKLB(ct, BOOL)
HOOKLB(ci, BOOL)
HOOKLB(pb, BOOL)
HOOKLB(pt, long)

static void setup_library(void) {
    Class k = objc_getClass("SBSearchBackdropView");
    if (!k) return;
    hook(k, "setTransitionProgress:", n_tp, &o_tp);
    hook(k, "setSpotlightBackgroundWeighting:", n_sw, &o_sw);
    hook(k, "completeTransitionSuccessfully:", n_ct, &o_ct);
    hook(k, "completeIncrementalTransitionSuccessfully:", n_ci, &o_ci);
    hook(k, "prepareForTransitionToBlurred:", n_pb, &o_pb);
    hook(k, "prepareForTransitionType:", n_pt, &o_pt);
}

// ---------------------------------------------------------------------------
// Bootloop guard: 2 short starts (<40s) in a row disables libr8q_smooth
// ---------------------------------------------------------------------------
static BOOL faulty(void) {
    const char *p = "/private/var/mobile/Library/r8q_smooth.starts";
    char b[2] = {'0', 0};
    int fd = open(p, O_RDWR | O_CREAT, 0644);
    if (fd < 0) return NO;
    if (read(fd, b, 1) != 1 || b[0] < '0' || b[0] > '9') b[0] = '0';
    int n = b[0] - '0';
    b[0] = n < 9 ? (char)(n + '1') : '9';
    pwrite(fd, b, 1, 0);
    close(fd);
    after(40, ^{
        int f = open(p, O_WRONLY);
        if (f >= 0) {
            pwrite(f, "0", 1, 0);
            close(f);
        }
    });
    if (n >= 2) fprintf(LOGF, "r8q_smooth: %d short starts in a row — disabled this boot\n", n);
    return n >= 2;
}

static void refresh_flags(void) {
    char b[16] = {0};
    int fd = open("/private/var/local/oslog/r8q_smooth.off", O_RDONLY);
    if (fd < 0) {
        off_g = off_w = off_m = off_l = NO;
    } else {
        read(fd, b, sizeof(b) - 1);
        close(fd);
        off_g = !*b || strchr(b, 'g') != NULL;
        off_w = !*b || strchr(b, 'w') != NULL;
        off_m = !*b || strchr(b, 'm') != NULL;
        off_l = !*b || strchr(b, 'l') != NULL;
    }
}

__attribute__((constructor))
static void r8q_smooth_init(void) {
    if (faulty()) return;
    refresh_flags();
    fprintf(LOGF, "r8q_smooth: initializing in pid %d\n", getpid());

    setup_materials();
    setup_library();

    after(11, ^{ ccready(); });
    after(8, ^{ sbup = YES; });

    hook(objc_getClass("SBTodayViewController"), "iconListView:didAddIconView:", n_added, &o_added);
    hook(objc_getClass("SBTodayViewController"), "viewWillAppear:", n_wa, &o_wa);
    hook(objc_getClass("SBTodayViewController"), "viewDidDisappear:", n_dd, &o_dd);
    hook(objc_getClass("SBHomeScreenController"),
         "_newTodayViewControllerWithIconManager:iconListModel:rootFolder:location:", n_new, &o_new);

    // 1 Hz Clock icon tick (instead of 60 Hz sweep)
    Class clk1 = objc_getClass("SBHClockApplicationIconImageView");
    Class clk2 = objc_getClass("SBClockApplicationIconImageView");
    if (clk1 && hook(clk1, "sweepsSecondHand", n_sweep, &o_sweep)) {
        fprintf(LOGF, "r8q_smooth: hooked SBHClockApplicationIconImageView sweepsSecondHand -> NO\n");
    } else if (clk2 && hook(clk2, "sweepsSecondHand", n_sweep, &o_sweep)) {
        fprintf(LOGF, "r8q_smooth: hooked SBClockApplicationIconImageView sweepsSecondHand -> NO\n");
    }

    dispatch_async(dispatch_get_main_queue(), ^{
        for (NSString *n in @[UIAccessibilityReduceTransparencyStatusDidChangeNotification,
                              UIAccessibilityDarkerSystemColorsStatusDidChangeNotification]) {
            [NSNotificationCenter.defaultCenter addObserverForName:n object:nil
                                                             queue:NSOperationQueue.mainQueue
                                                        usingBlock:^(NSNotification *x) { ccGen++; }];
        }
        for (NSString *n in @[@"UIViewGlassLegibilityUpdateNotification", @"UIViewGlassTintAmountUpdateNotification"]) {
            int t;
            notify_register_dispatch(n.UTF8String, &t, dispatch_get_main_queue(), ^(int q) { ccGen++; });
        }

        CCW = objc_getClass("SBControlCenterWindow");
        if (CCW) {
            hook(UIView.class, "_updateBackground", n_ub, &o_ub);
            hook(UIView.class, "_traitCollectionDidChangeInternal:", n_tc, &o_tc);
        } else {
            fprintf(LOGF, "r8q_smooth: no SBControlCenterWindow\n");
        }
        hook(objc_getClass("SBIconListView"), "setContentVisibility:", n_vis, &o_vis);
        hook(objc_getClass("SBHWidgetStackViewController"), "forcesVisible", n_fv, &o_fv);
        hook(objc_getClass("_UIMotionEffectEngine"), "_shouldGenerateUpdates", n_gen, &o_gen);

        static dispatch_source_t T;
        T = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
        dispatch_source_set_timer(T, DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC, 100 * NSEC_PER_MSEC);
        dispatch_source_set_event_handler(T, ^{
            lbtick();
            refresh_flags();
            static unsigned last_skipped;
            if (cc_skipped != last_skipped) {
                last_skipped = cc_skipped;
                fprintf(LOGF, "r8q_smooth: CC glass kept=%u built=%u\n", cc_skipped, cc_done);
            }
        });
        dispatch_resume(T);
        fprintf(LOGF, "r8q_smooth: all hooks active\n");
    });
}
