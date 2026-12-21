// The Rust caller owns the policy and pins the PID and window number.
// No display capture, window activation, clipboard or temporary image files.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#include <dlfcn.h>

void desktop_request_accessibility(void) {
    @autoreleasepool {
        NSDictionary *options = @{(__bridge NSString *)kAXTrustedCheckOptionPrompt: @YES};
        AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)options);
    }
}

void desktop_open_privacy(bool accessibility) {
    @autoreleasepool {
        NSString *pane = accessibility
            ? @"x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
            : @"x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture";
        [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:pane]];
    }
}

// Optional, for the operator hint only. Never use attribution to authorize access.
pid_t desktop_responsible_pid(pid_t pid) {
    pid_t (*responsible)(pid_t) = dlsym(RTLD_DEFAULT, "responsibility_get_pid_responsible_for_pid");
    return responsible ? responsible(pid) : -1;
}

// Missing console state cannot authorize foreground input.
bool hrns_query_session_state(void) {
    @autoreleasepool {
        NSDictionary *session = CFBridgingRelease(CGSessionCopyCurrentDictionary());
        NSNumber *console = session[(__bridge NSString *)kCGSessionOnConsoleKey];
        NSNumber *locked = session[@"CGSSessionScreenIsLocked"];
        return ![console isKindOfClass:NSNumber.class] || !console.boolValue ||
            (locked && (![locked isKindOfClass:NSNumber.class] || locked.boolValue));
    }
}

typedef struct {
    pid_t pid;
    CGWindowID window;
    CGRect bounds;
    char name[512], bundle[512], executable[512];
} Target;

pid_t desktop_frontmost_pid(void) {
    @autoreleasepool {
        return NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier;
    }
}

CGWindowID desktop_mouse_window(CGEventRef event) {
    @autoreleasepool {
        return (CGWindowID)[NSEvent eventWithCGEvent:event].windowNumber;
    }
}

// Preserve the pinned window in each drive event. The Quartz "under pointer"
// fields alone leave NSEvent.windowNumber at zero. Use AppKit to encode
// the retained destination, then set the actual global Quartz point.
CGEventRef desktop_create_mouse_event(CGEventSourceRef source, CGWindowID window,
                                      uint32_t kind, CGPoint point, uint16_t number) {
    @autoreleasepool {
        if (!window || (kind != kCGEventLeftMouseDown && kind != kCGEventLeftMouseDragged &&
                        kind != kCGEventLeftMouseUp)) return NULL;
        NSEvent *mouse = [NSEvent mouseEventWithType:(NSEventType)kind location:NSZeroPoint
            modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:window
            context:nil eventNumber:number clickCount:1 pressure:kind == kCGEventLeftMouseUp ? 0 : 1];
        CGEventRef event = CGEventCreateCopy(mouse.CGEvent);
        if (!event) return NULL;
        CGEventSetSource(event, source);
        CGEventSetLocation(event, point);
        CGEventSetIntegerValueField(event, kCGMouseEventWindowUnderMousePointer, window);
        CGEventSetIntegerValueField(event, kCGMouseEventWindowUnderMousePointerThatCanHandleThisEvent, window);
        if (desktop_mouse_window(event) != window) {
            CFRelease(event);
            return NULL;
        }
        return event;
    }
}

bool hrns_live_sharing(void);

// While hrns streams a window, macOS puts its own "sharing" badge in that
// window's title bar, as a front layer-0 window of the same app. It is not a
// replaced target. Only a badge-sized window inside the title bar qualifies, so
// a sheet, dialog or popover still counts as a changed window.
bool desktop_sharing_badge(const double *badge, const double *window) {
    CGRect b = CGRectMake(badge[0],badge[1],badge[2],badge[3]);
    CGRect w = CGRectMake(window[0],window[1],window[2],window[3]);
    CGRect title = CGRectMake(w.origin.x, w.origin.y, w.size.width, MIN(40, w.size.height/2));
    return !CGRectIsEmpty(b) && b.size.width <= 80 && b.size.height <= 24 && CGRectContainsRect(title, b);
}

static bool skip_badge(NSArray *windows, NSUInteger index, pid_t pid, CGRect b) {
    for (NSUInteger i = index + 1; i < windows.count; i++) {
        NSDictionary *next = windows[i];
        CGRect w;
        if ([next[(id)kCGWindowLayer] intValue] != 0 || [next[(id)kCGWindowOwnerPID] intValue] != pid) continue;
        return CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)next[(id)kCGWindowBounds], &w)
            && desktop_sharing_badge((double[]){b.origin.x,b.origin.y,b.size.width,b.size.height},
                                     (double[]){w.origin.x,w.origin.y,w.size.width,w.size.height});
    }
    return false;
}

bool desktop_window(const char *target, Target *out, CGWindowID pinned) {
    @autoreleasepool {
        NSString *wanted = [NSString stringWithUTF8String:target];
        NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
        NSUInteger index = 0;
        for (NSDictionary *entry in windows) {
            NSUInteger at = index++;
            if ([entry[(id)kCGWindowLayer] intValue] != 0) continue;
            pid_t pid = [entry[(id)kCGWindowOwnerPID] intValue];
            NSRunningApplication *app = [NSRunningApplication runningApplicationWithProcessIdentifier:pid];
            NSString *name = app.localizedName ?: entry[(id)kCGWindowOwnerName];
            NSString *bundle = app.bundleIdentifier ?: @"";
            NSString *exe = app.executableURL.lastPathComponent;
            if (![wanted isEqual:name] && ![wanted isEqual:bundle]) continue;
            if (out->pid && out->pid != pid) return false; // ambiguous app
            out->pid = pid;
            // Only observation of an attached sheet may request the already
            // pinned parent. Dispatch still requires the frontmost window.
            if (out->window || (pinned && [entry[(id)kCGWindowNumber] unsignedIntValue] != pinned)) continue;
            CGRect frame;
            if (hrns_live_sharing() && CGRectMakeWithDictionaryRepresentation(
                    (__bridge CFDictionaryRef)entry[(id)kCGWindowBounds], &frame) && skip_badge(windows, at, pid, frame)) continue;
            out->window = [entry[(id)kCGWindowNumber] unsignedIntValue];
            if (!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)entry[(id)kCGWindowBounds], &out->bounds)
                || ![name getCString:out->name maxLength:sizeof(out->name) encoding:NSUTF8StringEncoding]
                || ![bundle getCString:out->bundle maxLength:sizeof(out->bundle) encoding:NSUTF8StringEncoding]
                || ![exe getCString:out->executable maxLength:sizeof(out->executable) encoding:NSUTF8StringEncoding]) return false;
        }
        return out->pid > 1 && out->window != 0;
    }
}

// Blocks capture only owned objects and scalar IDs. A timeout cannot leave a
// completion handler writing through a pointer into the caller's stack.
size_t desktop_capture(pid_t pid, CGWindowID number, uint8_t *dst, size_t size, const double *canvas) {
    @autoreleasepool {
        if (@available(macOS 14.2, *)) {
            dispatch_semaphore_t ready = dispatch_semaphore_create(0);
            __block SCWindow *target = nil;
            [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
                completionHandler:^(SCShareableContent *content, NSError *error) {
                    for (SCWindow *w in content.windows) {
                        if (w.windowID == number && w.owningApplication.processID == pid) {
                            target = w;
                            break;
                        }
                    }
                    dispatch_semaphore_signal(ready);
                }];
            if (dispatch_semaphore_wait(ready, dispatch_time(DISPATCH_TIME_NOW, 3*NSEC_PER_SEC)) || !target) return 0;
            SCContentFilter *filter = [[SCContentFilter alloc] initWithDesktopIndependentWindow:target];
            SCStreamConfiguration *config = [[SCStreamConfiguration alloc] init];
            config.width = 1024;
            config.height = 576;
            config.scalesToFit = YES;
            // The normal planning image retains its aspect ratio. For the
            // local-only drag comparison map the window directly onto the
            // fixed raster, without letterboxing. Crop before JPEG compression.
            BOOL compareCanvas = canvas != NULL;
            config.preservesAspectRatio = !compareCanvas;
            CGRect crop = CGRectMake(0, 0, config.width, config.height);
            if (canvas) {
                CGRect frame = target.frame;
                if (CGRectIsEmpty(frame)) return 0;
                for (int i = 0; i < 4; i++) if (!isfinite(canvas[i])) return 0;
                CGRect region = CGRectMake(canvas[0], canvas[1], canvas[2], canvas[3]);
                if (CGRectIsEmpty(region) || !CGRectContainsRect(frame, region)) return 0;
                double sx = config.width / frame.size.width, sy = config.height / frame.size.height;
                double x = ceil((canvas[0] - frame.origin.x) * sx);
                double y = ceil((canvas[1] - frame.origin.y) * sy);
                double right = floor((CGRectGetMaxX(region) - frame.origin.x) * sx);
                double bottom = floor((CGRectGetMaxY(region) - frame.origin.y) * sy);
                if (right <= x || bottom <= y) return 0;
                crop = CGRectMake(x, y, right - x, bottom - y);
            }
            config.showsCursor = NO;
            config.ignoreShadowsSingleWindow = YES;
            config.includeChildWindows = NO;
            __block NSData *jpeg = nil;
            [SCScreenshotManager captureImageWithFilter:filter configuration:config
                completionHandler:^(CGImageRef image, NSError *error) {
                    if (image && CGImageGetWidth(image)==1024 && CGImageGetHeight(image)==576) {
                        CGImageRef region = compareCanvas ? CGImageCreateWithImageInRect(image, crop) : CGImageRetain(image);
                        if (!region) {
                            dispatch_semaphore_signal(ready);
                            return;
                        }
                        NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithCGImage:region];
                        CGImageRelease(region);
                        for (NSNumber *quality in @[@0.75, @0.5, @0.3]) {
                            jpeg = [bitmap representationUsingType:NSBitmapImageFileTypeJPEG
                                properties:@{NSImageCompressionFactor:quality}];
                            if (jpeg.length && jpeg.length<=size) break;
                        }
                    }
                    dispatch_semaphore_signal(ready);
                }];
            if (dispatch_semaphore_wait(ready, dispatch_time(DISPATCH_TIME_NOW, 3*NSEC_PER_SEC))
                || !jpeg.length || jpeg.length>size) return 0;
            memcpy(dst, jpeg.bytes, jpeg.length);
            return jpeg.length;
        }
        return 0;
    }
}

// Resolve only an explicitly named, unambiguous running app. No frontmost
// fallback: a partial spoken in the terminal must never capture the terminal.
bool desktop_mentioned(const char *text, char *name, size_t size) {
    @autoreleasepool {
        NSString *words = [NSString stringWithUTF8String:text];
        NSString *match = nil;
        for (NSRunningApplication *app in NSWorkspace.sharedWorkspace.runningApplications) {
            if (app.activationPolicy != NSApplicationActivationPolicyRegular) continue;
            for (NSString *label in @[app.localizedName ?: @"", app.bundleIdentifier ?: @""]) {
                if (label.length < 2 || [words rangeOfString:label options:NSCaseInsensitiveSearch].location == NSNotFound) continue;
                if (match) return false;
                match = label;
                break;
            }
        }
        return match && [match getCString:name maxLength:size encoding:NSUTF8StringEncoding];
    }
}
