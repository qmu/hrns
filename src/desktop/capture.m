// The Rust caller owns the policy and pins the PID and window number.
// No display capture, window activation, clipboard or temporary image files.
#import <AppKit/AppKit.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>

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

bool desktop_window(const char *target, Target *out, CGWindowID pinned) {
    @autoreleasepool {
        NSString *wanted = [NSString stringWithUTF8String:target];
        NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
        for (NSDictionary *entry in windows) {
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
size_t desktop_capture(pid_t pid, CGWindowID number, uint8_t *dst, size_t size) {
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
            config.preservesAspectRatio = YES;
            config.showsCursor = NO;
            config.ignoreShadowsSingleWindow = YES;
            config.includeChildWindows = NO;
            __block NSData *jpeg = nil;
            [SCScreenshotManager captureImageWithFilter:filter configuration:config
                completionHandler:^(CGImageRef image, NSError *error) {
                    if (image && CGImageGetWidth(image)==1024 && CGImageGetHeight(image)==576) {
                        NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithCGImage:image];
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
