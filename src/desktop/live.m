// A single independent window, or the display it is on. The stream output never waits for AX, ImageIO
// or a viewer. New complete samples replace the previous sample in place.
#import <AppKit/AppKit.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#import <ImageIO/ImageIO.h>
#import <sys/socket.h>
#import <fcntl.h>
#import <unistd.h>

@interface LiveWatch : NSObject
@property int socket;
@end
@implementation LiveWatch
- (void)locked:(NSNotification *)note { shutdown(_socket, SHUT_RDWR); }
- (void)dealloc {
    [NSDistributedNotificationCenter.defaultCenter removeObserver:self];
    close(_socket);
}
@end

void *hrns_live_watch(int fd) {
    @autoreleasepool {
        LiveWatch *watch = [LiveWatch new];
        watch.socket = fcntl(fd, F_DUPFD_CLOEXEC, 3);
        if (watch.socket < 0) return NULL;
        [NSDistributedNotificationCenter.defaultCenter addObserver:watch selector:@selector(locked:)
            name:@"com.apple.screenIsLocked" object:nil suspensionBehavior:NSNotificationSuspensionBehaviorDeliverImmediately];
        return (__bridge_retained void *)watch;
    }
}
void hrns_live_unwatch(void *p) {
    @autoreleasepool { (void)CFBridgingRelease(p); }
}

// Streams open in this process, and when the last one closed. The macOS badge
// can outlast the stream by about a second.
static _Atomic int streams;
static _Atomic double closed_at = -INFINITY;
bool hrns_live_sharing(void) {
    return streams > 0 || NSProcessInfo.processInfo.systemUptime - closed_at < 3;
}

API_AVAILABLE(macos(14.2))
@interface LiveWindow : NSObject <SCStreamOutput, SCStreamDelegate>
@property(strong) SCStream *stream;
@property(strong) id latest;
@property(strong) id snapshot;
@property BOOL stopped;
@property BOOL screen;
@property CGRect frame; // the captured area in global points
@property NSTimeInterval deadline;
@end

@implementation LiveWindow
- (void)stream:(SCStream *)stream didStopWithError:(NSError *)error {
    @synchronized(self) { self.stopped = YES; self.latest = nil; }
}
- (void)stream:(SCStream *)stream didOutputSampleBuffer:(CMSampleBufferRef)sample ofType:(SCStreamOutputType)type {
    @autoreleasepool {
        if (type != SCStreamOutputTypeScreen || !CMSampleBufferIsValid(sample)) return;
        NSArray *info = (__bridge NSArray *)CMSampleBufferGetSampleAttachmentsArray(sample, NO);
        NSNumber *status = info.firstObject[SCStreamFrameInfoStatus];
        @synchronized(self) {
            if (self.stopped || !status || status.intValue == SCFrameStatusIdle) return;
            if (status.intValue == SCFrameStatusComplete && CMSampleBufferDataIsReady(sample)) {
                self.latest = (__bridge id)CMSampleBufferGetImageBuffer(sample);
            } else if (status.intValue != SCFrameStatusStarted) {
                self.latest = nil;
                self.stopped = YES;
            }
        }
    }
}
- (void)bind:(SCWindow *)window content:(SCShareableContent *)content {
    SCContentFilter *filter = nil;
    double width = 1024, height = 576;
    self.frame = window.frame;
    if (self.screen) {
        width = 1280; height = 800;
        CGPoint center = CGPointMake(CGRectGetMidX(window.frame), CGRectGetMidY(window.frame));
        // The markers are drawn into the frame, so the overlay's own copy stays out.
        NSMutableArray *own = [NSMutableArray array];
        for (SCRunningApplication *app in content.applications)
            if (app.processID == getpid()) [own addObject:app];
        for (SCDisplay *display in content.displays) {
            if (!CGRectContainsPoint(display.frame, center)) continue;
            self.frame = display.frame;
            filter = [[SCContentFilter alloc] initWithDisplay:display excludingApplications:own exceptingWindows:@[]];
            break;
        }
    } else {
        filter = [[SCContentFilter alloc] initWithDesktopIndependentWindow:window];
    }
    if (!filter) { self.stopped = YES; return; }
    SCStreamConfiguration *config = [SCStreamConfiguration new];
    CGSize s = self.frame.size;
    double scale = MIN(width/s.width, height/s.height);
    config.width = MIN(width, ceil(s.width * scale));
    config.height = MIN(height, ceil(s.height * scale));
    config.scalesToFit = YES;
    config.preservesAspectRatio = YES;
    config.pixelFormat = kCVPixelFormatType_32BGRA;
    config.showsCursor = NO;
    config.capturesAudio = NO;
    config.includeChildWindows = NO;
    config.ignoreShadowsSingleWindow = YES;
    config.queueDepth = 3;
    config.minimumFrameInterval = CMTimeMake(1,12);
    SCStream *stream = [[SCStream alloc] initWithFilter:filter configuration:config delegate:self];
    dispatch_queue_t queue = dispatch_queue_create("hrns.window", DISPATCH_QUEUE_SERIAL);
    @synchronized(self) {
        if (self.stopped) return;
        if (![stream addStreamOutput:self type:SCStreamOutputTypeScreen sampleHandlerQueue:queue error:NULL]) {
            self.stopped = YES;
            return;
        }
        self.stream = stream;
        __weak LiveWindow *weak = self;
        [stream startCaptureWithCompletionHandler:^(NSError *error) {
            if (error) weak.stopped = YES;
        }];
    }
}
@end

void *hrns_live_open(pid_t pid, CGWindowID number, const double *rect, bool screen) {
    @autoreleasepool {
        if (@available(macOS 14.2, *)) {
            CGRect bounds = CGRectMake(rect[0],rect[1],rect[2],rect[3]);
            if (CGRectIsEmpty(bounds)) return NULL;
            LiveWindow *live = [LiveWindow new];
            live.screen = screen;
            live.deadline = NSProcessInfo.processInfo.systemUptime + 3;
            __weak LiveWindow *weak = live;
            [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
                completionHandler:^(SCShareableContent *content, NSError *error) {
                    for (SCWindow *w in content.windows) {
                        if (w.windowID == number && w.owningApplication.processID == pid &&
                            CGRectEqualToRect(w.frame, bounds)) {
                            [weak bind:w content:content];
                            return;
                        }
                    }
                    weak.stopped = YES;
                }];
            streams++;
            return (__bridge_retained void *)live;
        }
        return NULL;
    }
}

void hrns_live_close(void *p) {
    @autoreleasepool {
        if (@available(macOS 14.2, *)) {
            LiveWindow *live = CFBridgingRelease(p);
            @synchronized(live) {
                live.stopped = YES;
                live.latest = nil;
                live.snapshot = nil;
                [live.stream stopCaptureWithCompletionHandler:nil];
                live.stream = nil;
            }
            closed_at = NSProcessInfo.processInfo.systemUptime;
            streams--;
        }
    }
}

// Freeze the sample before inspecting its window. AX never authorizes a
// newer sample that arrived during the walk.
bool hrns_live_take(void *p) {
    @autoreleasepool {
        if (@available(macOS 14.2, *)) {
            LiveWindow *live = (__bridge LiveWindow *)p;
            @synchronized(live) {
                live.snapshot = live.latest;
                return !live.stopped && (live.snapshot || NSProcessInfo.processInfo.systemUptime < live.deadline);
            }
        }
        return false;
    }
}

static CGRect marker(const double *v) { return CGRectMake(v[0],v[1],v[2],v[3]); }

static CGImageRef compose(CVPixelBufferRef pixel, const double *bounds, const double *masks,
                          size_t count, const double *g) {
    size_t w = CVPixelBufferGetWidth(pixel), h = CVPixelBufferGetHeight(pixel);
    if (!w || !h || w > 1280 || h > 800 || CVPixelBufferGetPixelFormatType(pixel) != kCVPixelFormatType_32BGRA ||
        CVPixelBufferLockBaseAddress(pixel, kCVPixelBufferLock_ReadOnly)) return NULL;
    CGColorSpaceRef rgb = CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx = CGBitmapContextCreate(NULL,w,h,8,0,rgb,kCGBitmapByteOrder32Little|kCGImageAlphaPremultipliedFirst);
    CGColorSpaceRelease(rgb);
    if (ctx) {
        uint8_t *src = CVPixelBufferGetBaseAddress(pixel), *dst = CGBitmapContextGetData(ctx);
        for (size_t row=0; row<h; ++row)
            memcpy(dst + row*CGBitmapContextGetBytesPerRow(ctx), src + row*CVPixelBufferGetBytesPerRow(pixel), 4*w);
    }
    CVPixelBufferUnlockBaseAddress(pixel, kCVPixelBufferLock_ReadOnly);
    if (!ctx) return NULL;
    double scale = MIN(w/bounds[2],h/bounds[3]);
    CGContextTranslateCTM(ctx,w/2.,h/2.);
    CGContextScaleCTM(ctx,scale,-scale);
    CGContextTranslateCTM(ctx,-bounds[0]-bounds[2]/2.,-bounds[1]-bounds[3]/2.);
    CGContextClipToRect(ctx,marker(bounds));
    CGContextSetLineWidth(ctx,3/scale);
    if (g[2]>0 && g[3]>0) {
        CGContextSetRGBStrokeColor(ctx,1,.82,0,1);
        CGContextStrokeEllipseInRect(ctx,CGRectInset(marker(g),-4/scale,-4/scale));
    }
    if (g[6]>=0) {
        CGContextSetRGBFillColor(ctx,0,.9,1,1);
        CGContextSetRGBStrokeColor(ctx,0,.9,1,1);
        CGRect center = CGRectMake(g[4],g[5],0,0);
        CGContextFillEllipseInRect(ctx,CGRectInset(center,-6/scale,-6/scale));
        double r = (10+20*g[6])/scale;
        if (g[6]>0) CGContextStrokeEllipseInRect(ctx,CGRectInset(center,-r,-r));
    }
    CGContextSetShouldAntialias(ctx,false);
    CGContextSetRGBFillColor(ctx,0,0,0,1);
    for (size_t i=0; i<count; ++i)
        CGContextFillRect(ctx,CGRectInset(marker(masks+4*i),-4/scale-2,-4/scale-2));
    CGImageRef result = CGBitmapContextCreateImage(ctx);
    CGContextRelease(ctx);
    return result;
}

ssize_t hrns_live_jpeg(void *p, const double *bounds, const double *masks, size_t count,
                       const double *glyphs, uint8_t *dst, size_t cap) {
    @autoreleasepool {
        if (@available(macOS 14.2, *)) {
            LiveWindow *live = (__bridge LiveWindow *)p;
            if (live.stopped) return -1;
            if (!live.snapshot) return 0;
            CGRect f = live.frame;
            double area[] = {f.origin.x,f.origin.y,f.size.width,f.size.height};
            CGImageRef image = compose((__bridge CVPixelBufferRef)live.snapshot,live.screen ? area : bounds,masks,count,glyphs);
            live.snapshot = nil;
            if (!image) return -1;
            NSMutableData *data = nil;
            bool ok = true;
            // A busy display can exceed the frame limit. Lower quality beats no picture.
            for (NSNumber *quality in live.screen ? @[@0.65,@0.35,@0.15] : @[@0.65]) {
                data = [NSMutableData data];
                CGImageDestinationRef out = CGImageDestinationCreateWithData((__bridge CFMutableDataRef)data,CFSTR("public.jpeg"),1,NULL);
                if (out) CGImageDestinationAddImage(out,image,(__bridge CFDictionaryRef)@{
                    (__bridge NSString *)kCGImageDestinationLossyCompressionQuality:quality});
                ok = out && CGImageDestinationFinalize(out);
                if (out) CFRelease(out);
                if (!ok || data.length<=cap) break;
            }
            CGImageRelease(image);
            if (!ok || live.stopped) return -1;
            if (data.length>cap) return 0;
            memcpy(dst,data.bytes,data.length);
            return data.length;
        }
        return -1;
    }
}
