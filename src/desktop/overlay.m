// Only the helper process enters AppKit's main loop. Coordinates from AX and
// Quartz are global, with y increasing down from the top of the main display.
#import <AppKit/AppKit.h>
#import <sys/socket.h>
#import <unistd.h>

static NSPanel *panel(NSRect frame) {
    NSPanel *p = [[NSPanel alloc] initWithContentRect:frame
        styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
        backing:NSBackingStoreBuffered defer:NO];
    p.sharingType = NSWindowSharingNone;
    p.opaque = NO;
    p.backgroundColor = NSColor.clearColor;
    p.hasShadow = NO;
    p.ignoresMouseEvents = YES;
    p.hidesOnDeactivate = NO;
    p.level = NSScreenSaverWindowLevel;
    p.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces |
        NSWindowCollectionBehaviorFullScreenAuxiliary | NSWindowCollectionBehaviorStationary;
    return p;
}

static void reply(char c) {
    if (write(STDIN_FILENO, &c, 1) != 1) _exit(1);
}

static void strokeHint(NSBezierPath *path) {
    [NSColor.blackColor setStroke]; path.lineWidth = 7; [path stroke];
    [NSColor.systemYellowColor setStroke]; path.lineWidth = 4; [path stroke];
}

// Only the outline may be shared. Labels, model routes, approval details
// and listening text stay on private panels, including in guide mode.
@interface GuideRing : NSView
@property BOOL acknowledged;
@end
@implementation GuideRing
- (void)drawRect:(NSRect)dirty {
    NSRectFillUsingOperation(dirty,NSCompositingOperationClear);
    strokeHint([NSBezierPath bezierPathWithOvalInRect:NSInsetRect(self.bounds,4,4)]);
    if (!_acknowledged) {
        _acknowledged = YES;
        // Layer-backed views can draw after update: returns. Acknowledge
        // this particular outline just once, after the main-thread update.
        dispatch_async(dispatch_get_main_queue(), ^{
            reply(self.window.isVisible ? '+' : '-');
        });
    }
}
@end

@interface Ink : NSView
@property(copy) NSString *route;
@property(copy) NSDictionary *data;
@property NSPoint origin;
@property(copy) NSArray *cursor;
@property CGFloat ripple;
@property BOOL cursorDrawn;
@end

@implementation Ink
- (BOOL)isFlipped { return YES; }
- (NSPoint)point:(NSArray *)a {
    return NSMakePoint([a[0] doubleValue]-_origin.x, [a[1] doubleValue]-_origin.y);
}
- (void)badge:(NSString *)text at:(NSPoint)p {
    NSDictionary *attrs = @{NSFontAttributeName:[NSFont systemFontOfSize:15 weight:NSFontWeightSemibold],
        NSForegroundColorAttributeName:NSColor.whiteColor};
    NSSize limit = NSMakeSize(MIN(720, self.bounds.size.width-48), 140);
    NSRect box = [text boundingRectWithSize:limit options:NSStringDrawingUsesLineFragmentOrigin
        attributes:attrs context:nil];
    box.size.width = ceil(box.size.width)+28;
    box.size.height = ceil(box.size.height)+18;
    box.origin.x = MAX(8,MIN(p.x,self.bounds.size.width-box.size.width-8));
    box.origin.y = MAX(8,MIN(p.y,self.bounds.size.height-box.size.height-8));
    [[NSColor colorWithWhite:0.08 alpha:0.94] setFill];
    [[NSBezierPath bezierPathWithRoundedRect:box xRadius:14 yRadius:14] fill];
    [text drawInRect:NSInsetRect(box,12,8) withAttributes:attrs];
}
- (NSRect)cursorBounds {
    if (!_cursor) return NSZeroRect;
    NSPoint p = [self point:_cursor];
    return NSMakeRect(p.x-38,p.y-38,80,80);
}
- (void)drawCursor {
    NSPoint p = [self point:_cursor];
    NSColor *accent = [NSColor colorWithSRGBRed:0.10 green:0.85 blue:1 alpha:1];
    if (_ripple > 0) {
        CGFloat r = 7 + 26 * _ripple;
        NSBezierPath *pulse = [NSBezierPath bezierPathWithOvalInRect:NSMakeRect(p.x-r,p.y-r,2*r,2*r)];
        [[accent colorWithAlphaComponent:1-_ripple] setStroke];
        pulse.lineWidth = 5;
        [pulse stroke];
    }
    // Cyan, white-edged dart with the tip exactly at the Quartz point.
    NSBezierPath *dart = NSBezierPath.bezierPath;
    [dart moveToPoint:p];
    [dart lineToPoint:NSMakePoint(p.x+29,p.y+14)];
    [dart lineToPoint:NSMakePoint(p.x+15,p.y+17)];
    [dart lineToPoint:NSMakePoint(p.x+10,p.y+30)];
    [dart closePath];
    dart.lineJoinStyle = NSLineJoinStyleRound;
    [NSColor.blackColor setStroke]; dart.lineWidth = 6; [dart stroke];
    [NSColor.whiteColor setStroke]; dart.lineWidth = 3; [dart stroke];
    [accent setFill]; [dart fill];
    _cursorDrawn = NSIntersectsRect(dart.bounds, self.bounds);
}
- (void)drawRect:(NSRect)dirty {
    NSRectFillUsingOperation(dirty,NSCompositingOperationClear);
    NSPoint hint = NSMakePoint(22,90);
    NSArray *r = _data[@"rect"];
    NSBezierPath *path = nil;
    if (r) {
        NSPoint p = [self point:r];
        NSRect rect = NSMakeRect(p.x,p.y,[r[2] doubleValue],[r[3] doubleValue]);
        path = [NSBezierPath bezierPathWithOvalInRect:NSInsetRect(rect,-7,-7)];
        hint = NSMakePoint(p.x,NSMaxY(rect)+12);
    }
    if (_data[@"point"]) hint = [self point:_data[@"point"]];
    if (_data[@"end"]) {
        NSPoint tip = [self point:_data[@"end"]];
        CGFloat a = atan2(tip.y-hint.y,tip.x-hint.x);
        path = NSBezierPath.bezierPath;
        [path moveToPoint:hint]; [path lineToPoint:tip];
        for (int i=-1;i<=1;i+=2) {
            [path moveToPoint:tip];
            [path lineToPoint:NSMakePoint(tip.x-18*cos(a+i*.5),tip.y-18*sin(a+i*.5))];
        }
    }
    if (path && !_data[@"separateRing"]) strokeHint(path);
    [self badge:_route at:NSMakePoint(22,44)];
    if ([_data[@"text"] length]) [self badge:_data[@"text"] at:hint];
    if (_data[@"key"]) {
        NSString *key = [_data[@"key"] stringByReplacingOccurrencesOfString:@"cmd+" withString:@"⌘ "];
        [self badge:[NSString stringWithFormat:@"⌨  %@",key.uppercaseString]
                 at:NSMakePoint(hint.x,hint.y-54-[r[3] doubleValue])];
    } else if ([_data[@"typing"] boolValue]) {
        [self badge:@"Ⅰ  Type" at:NSMakePoint(hint.x,hint.y-54-[r[3] doubleValue])];
    }
    if (_cursor) [self drawCursor];
}
@end

@interface Overlay : NSObject
@property(strong) NSPanel *glass, *pill, *ring;
@property BOOL guide;
@property(strong) Ink *ink;
@property(strong) NSButton *allow;
@property NSTimeInterval earliest;
@property(copy) NSString *app, *routePrefix, *routeSuffix;
@property NSInteger targetNumber;
@property pid_t targetPid;
@end

@implementation Overlay
// Run on the helper's AppKit main thread. Only glass exists in drive:
// the cursor, halo and ripple are drawn in that same window. Never report
// window titles or enumerate windows behind the first non-glass surface.
- (void)probe:(NSArray *)coords {
    CGPoint point = CGPointMake([coords[0] doubleValue], [coords[1] doubleValue]);
    CGFloat top = CGRectGetMaxY(CGDisplayBounds(CGMainDisplayID()));
    NSPoint at = NSMakePoint(point.x, top - point.y);
    NSInteger glass = _glass.windowNumber;
    BOOL ignores = _glass.isVisible && glass > 0 && _glass.ignoresMouseEvents;
    NSMutableArray *hits = [NSMutableArray array];
    NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly, kCGNullWindowID));
    for (NSDictionary *entry in windows) {
        CGRect bounds;
        NSDictionary *rect = entry[(id)kCGWindowBounds];
        if (!rect || !CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)rect, &bounds)) break;
        if (!CGRectContainsPoint(bounds, point)) continue;
        NSNumber *number = entry[(id)kCGWindowNumber];
        NSNumber *pid = entry[(id)kCGWindowOwnerPID];
        NSNumber *layer = entry[(id)kCGWindowLayer];
        NSString *name = entry[(id)kCGWindowOwnerName];
        if (!number || !pid || !layer) break;
        [hits addObject:@{@"number":number, @"owner_pid":pid, @"layer":layer,
            @"owner_name":name.length <= 256 && name ? name : NSNull.null}];
        if (hits.count >= 2 || !ignores || pid.intValue != getpid() || number.integerValue != glass) break;
    }
    NSInteger hit = top > 0 ? [NSWindow windowNumberAtPoint:at belowWindowWithWindowNumber:0] : 0;
    NSInteger below = 0;
    if (ignores && hit == glass && hits.count == 2) {
        below = [NSWindow windowNumberAtPoint:at belowWindowWithWindowNumber:glass];
    }
    NSDictionary *reply = @{
        @"frontmost_pid":@(NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier),
        @"glass":@(MAX(0,glass)), @"ignores_mouse_events":@(ignores),
        @"windows":hits, @"appkit":@(MAX(0,hit)), @"below":@(MAX(0,below))
    };
    NSData *data = [NSJSONSerialization dataWithJSONObject:reply options:0 error:nil];
    if (!data.length || data.length > 4096) _exit(1);
    uint16_t size = htons((uint16_t)data.length);
    if (write(STDIN_FILENO, &size, sizeof(size)) != sizeof(size) ||
        write(STDIN_FILENO, data.bytes, data.length) != data.length) _exit(1);
}
- (void)placeGlass {
    if (_guide) {
        _glass.level = NSFloatingWindowLevel;
        [_glass orderFrontRegardless];
    } else if (_targetNumber && NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier != _targetPid) {
        _glass.level = NSNormalWindowLevel;
        [_glass orderWindow:NSWindowAbove relativeTo:_targetNumber];
    } else {
        _glass.level = NSScreenSaverWindowLevel;
        [_glass orderFrontRegardless];
    }
}
- (void)activationChanged:(NSNotification *)note {
    [self placeGlass];
}
- (void)choose:(NSButton *)sender {
    if (!_pill || (sender == _allow && NSProcessInfo.processInfo.systemUptime < _earliest)) return;
    [_pill orderOut:nil];
    _pill = nil;
    reply(sender == _allow ? 'Y' : 'N');
}
- (void)confirm:(NSString *)text {
    NSRect f = _glass.frame;
    // This is an interactive approval dialog, never a pass-through overlay.
    _pill = panel(NSMakeRect(NSMidX(f)-280,NSMidY(f)-100,560,200));
    _pill.ignoresMouseEvents = NO;
    NSView *v = _pill.contentView;
    v.wantsLayer = YES;
    v.layer.cornerRadius = 20;
    v.layer.backgroundColor = NSColor.windowBackgroundColor.CGColor;
    NSTextField *title = [NSTextField labelWithString:@"hrns  •  Consequential or uncertain action"];
    title.font = [NSFont boldSystemFontOfSize:15];
    title.frame = NSMakeRect(20,156,520,26);
    [v addSubview:title];
    NSScrollView *scroll = [[NSScrollView alloc] initWithFrame:NSMakeRect(20,62,520,92)];
    scroll.hasVerticalScroller = YES;
    NSTextView *details = [[NSTextView alloc] initWithFrame:scroll.contentView.bounds];
    details.editable = NO;
    details.string = [NSString stringWithFormat:@"%@\n%@",_app,text];
    details.font = [NSFont monospacedSystemFontOfSize:14 weight:NSFontWeightRegular];
    scroll.documentView = details;
    [v addSubview:scroll];
    NSButton *deny = [NSButton buttonWithTitle:@"Deny" target:self action:@selector(choose:)];
    deny.frame = NSMakeRect(236,12,126,38);
    [v addSubview:deny];
    _allow = [NSButton buttonWithTitle:@"Allow once (3)" target:self action:@selector(choose:)];
    _allow.frame = NSMakeRect(366,12,172,38);
    _allow.enabled = NO;
    [v addSubview:_allow];
    [_pill orderFrontRegardless];
    [_pill displayIfNeeded];
    _earliest = NSProcessInfo.processInfo.systemUptime+3;
    NSButton *button = _allow;
    [NSTimer scheduledTimerWithTimeInterval:.1 repeats:YES block:^(NSTimer *timer) {
        double remaining = self.earliest-NSProcessInfo.processInfo.systemUptime;
        if (!self.pill || button != self.allow) { [timer invalidate]; return; }
        if (remaining > 0) {
            button.title = [NSString stringWithFormat:@"Allow once (%d)",(int)ceil(remaining)];
        } else {
            button.title = @"Allow once"; button.enabled = YES; [timer invalidate];
        }
    }];
}
- (void)update:(NSDictionary *)msg {
    if (msg[@"probe"]) { [self probe:msg[@"probe"]]; return; }
    if (!msg[@"mode"] && msg[@"number"] && msg[@"pid"] && msg[@"app"]) {
        _targetNumber = [msg[@"number"] integerValue];
        _targetPid = [msg[@"pid"] intValue];
        _app = msg[@"app"];
        _ink.route = [NSString stringWithFormat:@"%@%@%@", _routePrefix, _app, _routeSuffix];
        _ink.cursor = nil;
    }
    if (msg[@"mode"] || msg[@"number"] || (msg[@"rect"] && !msg[@"confirm"])) {
        NSArray *r = msg[@"window"] ?: msg[@"rect"];
        CGFloat top = NSMaxY(NSScreen.screens.firstObject.frame);
        NSPoint center = NSMakePoint([r[0] doubleValue]+[r[2] doubleValue]/2,
            top-[r[1] doubleValue]-[r[3] doubleValue]/2);
        NSScreen *screen = nil;
        for (NSScreen *s in NSScreen.screens) if (NSPointInRect(center,s.frame)) screen = s;
        if (!screen && msg[@"mode"]) screen = NSScreen.screens.firstObject;
        if (!screen) { reply('-'); return; }
        NSRect f = screen.frame;
        if (msg[@"mode"]) {
            _guide = [msg[@"mode"] isEqual:@"guide"];
            _glass = panel(f);
            _ink = [[Ink alloc] initWithFrame:_glass.contentView.bounds];
            _app = msg[@"app"];
            _routePrefix = [NSString stringWithFormat:@"hrns   %@   •   ", msg[@"mode"]];
            _routeSuffix = [NSString stringWithFormat:@"   |   Screen → %@   |   Actor → %@",
                msg[@"decision"],msg[@"actor"]];
            _ink.route = [NSString stringWithFormat:@"%@%@%@", _routePrefix, _app, _routeSuffix];
            _glass.contentView = _ink;
            if (!_guide && ![msg[@"mode"] isEqual:@"drive"]) {
                _targetNumber = [msg[@"number"] integerValue];
                _targetPid = [msg[@"pid"] intValue];
                [NSWorkspace.sharedWorkspace.notificationCenter addObserver:self
                    selector:@selector(activationChanged:) name:NSWorkspaceDidActivateApplicationNotification object:nil];
            }
            [self placeGlass];
        } else if (!NSEqualRects(f, _glass.frame)) {
            [_glass setFrame:f display:NO];
        }
        if (!msg[@"mode"] && _targetNumber) [self placeGlass];
        _ink.origin = NSMakePoint(NSMinX(f),top-NSMaxY(f));
    }
    if (_guide) {
        NSArray *r = msg[@"rect"];
        if (r) {
            CGFloat top = NSMaxY(NSScreen.screens.firstObject.frame);
            NSRect frame = NSMakeRect([r[0] doubleValue], top-[r[1] doubleValue]-[r[3] doubleValue],
                                      [r[2] doubleValue], [r[3] doubleValue]);
            if (NSIsEmptyRect(frame)) { reply('-'); return; }
            // Four points of stroke margin plus the usual seven-point outset.
            frame = NSInsetRect(frame,-11,-11);
            // Two independently ordered panels can overlap during a redirect.
            // Move one WindowServer surface, but require a fresh draw receipt.
            if (!_ring) {
                _ring = panel(frame);
                _ring.animationBehavior = NSWindowAnimationBehaviorNone;
                _ring.level = NSFloatingWindowLevel;
                _ring.sharingType = NSWindowSharingReadOnly;
            } else {
                [_ring setFrame:frame display:NO animate:NO];
            }
            GuideRing *outline = [[GuideRing alloc] initWithFrame:_ring.contentView.bounds];
            _ring.contentView = outline;
            [_ring orderFrontRegardless];
            [outline setNeedsDisplay:YES];
            [_ring displayIfNeeded];
            msg = @{@"rect":r, @"text":msg[@"text"] ?: @"", @"separateRing":@YES};
        } else {
            [_ring orderOut:nil];
            _ring = nil;
        }
    }
    if (msg[@"fade"]) {
        [NSAnimationContext runAnimationGroup:^(NSAnimationContext *context) {
            context.duration = 0.18;
            self.glass.animator.alphaValue = 0;
        } completionHandler:^{ reply('+'); }];
        return;
    }
    if (msg[@"cursor"]) {
        _ink.cursorDrawn = NO;
        NSRect old = _ink.cursorBounds;
        _ink.cursor = msg[@"cursor"];
        _ink.ripple = [msg[@"ripple"] doubleValue];
        [_ink setNeedsDisplayInRect:old];
        [_ink setNeedsDisplayInRect:_ink.cursorBounds];
    } else if (!msg[@"confirm"]) {
        _ink.data = msg;
        [_ink setNeedsDisplay:YES];
    }
    [_glass displayIfNeeded];
    if (_guide && _ring) return; // GuideRing replies from drawRect:.
    if (msg[@"cursor"] && [msg[@"arrived"] boolValue]) {
        // A layer-backed view can commit its drawing after this handler returns,
        // and repeated ripple frames at one point may be coalesced. Arrival is
        // certified by this helper: the glyph lies inside a visible, opaque panel.
        BOOL inside = NSIntersectsRect(_ink.cursorBounds, _ink.bounds)
            && _glass.isVisible && _glass.alphaValue > 0;
        reply(inside || _ink.cursorDrawn ? 'P' : '-');
        return;
    }
    if (msg[@"confirm"]) [self confirm:msg[@"confirm"]];
    reply('+');
}
@end

void desktop_overlay(pid_t parent) {
    @autoreleasepool {
        struct sockaddr_storage addr;
        socklen_t len = sizeof(addr);
        if (getpeername(0,(struct sockaddr *)&addr,&len) || addr.ss_family != AF_UNIX) return;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        Overlay *ui = [Overlay new];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
            char buf[16386];
            while (fgets(buf,sizeof(buf),stdin)) {
                @autoreleasepool {
                    NSData *line = [NSData dataWithBytes:buf length:strlen(buf)];
                    NSDictionary *msg = [NSJSONSerialization JSONObjectWithData:line options:0 error:nil];
                    if (![msg isKindOfClass:NSDictionary.class]) _exit(1);
                    dispatch_sync(dispatch_get_main_queue(), ^{[ui update:msg];});
                }
            }
            _exit(0);
        });
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0), ^{
            while (getppid()==parent) usleep(100000);
            _exit(0);
        });
        [NSApp run];
    }
}

// The voice helper has its own main loop and never needs a desktop target.
void desktop_listening(NSString *partial) {
    static NSPanel *bar;
    static Ink *ink;
    if (!partial) { [bar orderOut:nil]; return; }
    if (!bar) {
        NSRect screen = NSScreen.screens.firstObject.visibleFrame;
        bar = panel(NSMakeRect(NSMinX(screen),NSMinY(screen),screen.size.width,210));
        ink = [[Ink alloc] initWithFrame:bar.contentView.bounds];
        bar.contentView = ink;
    }
    ink.route = [@"hrns   ●   Listening    " stringByAppendingString:partial];
    [ink setNeedsDisplay:YES];
    [bar orderFrontRegardless];
    [bar displayIfNeeded];
}
