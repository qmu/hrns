// Separate AppKit main loop. stdin is the private full-duplex socket to the TUI.
// Keep all transitions on the main queue. The audio tap only appends PCM buffers.
#import <AppKit/AppKit.h>
#import <Speech/Speech.h>
#import <AVFoundation/AVFoundation.h>
#import <sys/socket.h>
#import <unistd.h>

extern void desktop_listening(NSString *partial);

// Replay starts when the complete, endpoint-trimmed recording is submitted.
static uint64_t submitted;
static void emit(NSString *kind, NSString *text) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:@{@"kind":kind,@"text":text ?: @"",
        @"submitted":@(submitted),@"at":@(clock_gettime_nsec_np(CLOCK_MONOTONIC))}
        options:0 error:NULL];
    if (!data || data.length > 16384) _exit(1);
    for (NSUInteger n = 0; n < data.length;) {
        ssize_t count = write(0, (const char *)data.bytes+n, data.length-n);
        if (count <= 0) _exit(1);
        n += count;
    }
    if (write(0,"\n",1) != 1) _exit(1);
}

@interface Voice : NSObject
@property(strong) SFSpeechRecognizer *recognizer;
@property(strong) SFSpeechRecognitionTask *task;
@property(strong) SFSpeechAudioBufferRecognitionRequest *request;
@property(strong) AVAudioEngine *engine;
@property(strong) AVSpeechSynthesizer *speaker;
@property(strong) NSTimer *silence, *deadline;
@property(copy) NSString *file;
@property NSUInteger generation;
@property BOOL tapped, continuous, ready;
@end

@implementation Voice
- (void)stopAudio {
    [_silence invalidate]; [_deadline invalidate];
    if (_tapped) { [_engine.inputNode removeTapOnBus:0]; _tapped = NO; }
    [_engine stop]; _engine = nil;
    [_request endAudio]; _request = nil;
    desktop_listening(nil);
}
- (void)reset {
    _generation++;
    [self stopAudio];
    [_task cancel]; _task = nil;
}
- (void)fail:(NSString *)message {
    [self reset];
    emit(@"error",message);
}
- (void)finish {
    if (!_request) return;
    [self stopAudio];
    // Never promote a partial on timeout.
    _deadline = [NSTimer scheduledTimerWithTimeInterval:5 repeats:NO block:^(NSTimer *t) {
        [self fail:@"On-device Speech Recognition did not return a final transcript."];
    }];
}
- (void)start {
    if (!_ready || _task) return;
    [_speaker stopSpeakingAtBoundary:AVSpeechBoundaryImmediate];
    if (!_recognizer.supportsOnDeviceRecognition || !_recognizer.available) {
        [self fail:@"On-device Speech Recognition unavailable for this locale. Check the language in macOS Dictation settings."];
        return;
    }
    SFSpeechRecognitionRequest *input;
    if (_file) {
        input = [[SFSpeechURLRecognitionRequest alloc] initWithURL:[NSURL fileURLWithPath:_file]];
    } else {
        _request = [SFSpeechAudioBufferRecognitionRequest new];
        input = _request;
    }
    input.requiresOnDeviceRecognition = YES;
    input.shouldReportPartialResults = YES;
    if (!input.requiresOnDeviceRecognition) {
        [self fail:@"On-device Speech Recognition required."]; return;
    }
    NSUInteger generation = ++_generation;
    if (_file) submitted = clock_gettime_nsec_np(CLOCK_MONOTONIC);
    _task = [_recognizer recognitionTaskWithRequest:input resultHandler:^(SFSpeechRecognitionResult *result, NSError *error) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (generation != self.generation) return;
            NSString *text = result.bestTranscription.formattedString ?: @"";
            if ([text lengthOfBytesUsingEncoding:NSUTF8StringEncoding] > 4096) {
                [self fail:@"Voice request exceeds 4096 bytes."]; return;
            }
            if (result.isFinal) {
                [self reset];
                emit(@"final",text);
            } else if (error) {
                if (!self.file && error.code == 1110) { // no speech detected
                    [self reset]; emit(@"final",@"");
                } else {
                    [self fail:@"On-device Speech Recognition failed. Check the locale and Speech Recognition permission."];
                }
            } else if (text.length) {
                emit(@"partial",text);
                if (!self.request) return;
                desktop_listening(text);
                if (self.continuous) {
                    [self.silence invalidate];
                    self.silence = [NSTimer scheduledTimerWithTimeInterval:1.15 repeats:NO
                        block:^(NSTimer *t) { [self finish]; }];
                }
            }
        });
    }];
    if (!_task) { [self fail:@"Cannot start on-device Speech Recognition."]; return; }
    if (_file) return;
    _engine = [AVAudioEngine new];
    AVAudioInputNode *node = _engine.inputNode;
    AVAudioFormat *format = [node outputFormatForBus:0];
    if (!format.channelCount || !format.sampleRate) {
        [self fail:@"Microphone unavailable. Check the input device."]; return;
    }
    SFSpeechAudioBufferRecognitionRequest *request = _request;
    [node installTapOnBus:0 bufferSize:1024 format:format block:^(AVAudioPCMBuffer *buffer, AVAudioTime *time) {
        [request appendAudioPCMBuffer:buffer];
    }];
    _tapped = YES;
    [_engine prepare];
    if (![_engine startAndReturnError:NULL]) {
        [self fail:@"Cannot start Microphone. Check macOS Privacy & Security."]; return;
    }
    desktop_listening(@"");
    _deadline = [NSTimer scheduledTimerWithTimeInterval:50 repeats:NO block:^(NSTimer *t) { [self finish]; }];
}
- (void)authorize {
    SFSpeechRecognizerAuthorizationStatus speech = SFSpeechRecognizer.authorizationStatus;
    if (!_file && speech == SFSpeechRecognizerAuthorizationStatusNotDetermined) {
        [SFSpeechRecognizer requestAuthorization:^(SFSpeechRecognizerAuthorizationStatus s) {
            dispatch_async(dispatch_get_main_queue(), ^{ [self authorize]; });
        }];
        return;
    }
    if (speech != SFSpeechRecognizerAuthorizationStatusAuthorized) {
        [self fail:@"Speech Recognition permission required in macOS Privacy & Security."]; return;
    }
    if (!_file) {
        AVAuthorizationStatus mic = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
        if (mic == AVAuthorizationStatusNotDetermined) {
            [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio completionHandler:^(BOOL ok) {
                dispatch_async(dispatch_get_main_queue(), ^{ [self authorize]; });
            }];
            return;
        }
        if (mic != AVAuthorizationStatusAuthorized) {
            [self fail:@"Microphone permission required in macOS Privacy & Security."]; return;
        }
    }
    _ready = YES;
    emit(@"ready",@"");
}
- (void)command:(NSDictionary *)msg {
    @try {
        if (msg[@"locale"]) {
            NSString *tag = msg[@"locale"];
            NSLocale *locale = tag.length ? [NSLocale localeWithLocaleIdentifier:tag] : NSLocale.currentLocale;
            _file = msg[@"file"];
            _continuous = [msg[@"open"] boolValue];
            _recognizer = [[SFSpeechRecognizer alloc] initWithLocale:locale];
            if (!_recognizer.supportsOnDeviceRecognition) {
                [self fail:@"On-device Speech Recognition unavailable for this locale. Check the language in macOS Dictation settings."];
                return;
            }
            [self authorize];
        } else if (msg[@"start"]) [self start];
        else if (msg[@"finish"]) [self finish];
        else if (msg[@"say"] && _ready && !_file && (!_task || _continuous)) {
            if (!_speaker) _speaker = [AVSpeechSynthesizer new];
            if (_speaker.speaking) return;
            AVSpeechUtterance *line = [AVSpeechUtterance speechUtteranceWithString:msg[@"say"]];
            line.voice = [AVSpeechSynthesisVoice voiceWithLanguage:_recognizer.locale.localeIdentifier];
            [_speaker speakUtterance:line];
        }
    } @catch (NSException *e) {
        [self fail:@"Voice unavailable. Check Microphone, Speech Recognition and input device."];
    }
}
@end

void desktop_voice(pid_t parent) {
    @autoreleasepool {
        struct sockaddr_storage addr;
        socklen_t len = sizeof(addr);
        if (getpeername(0,(struct sockaddr *)&addr,&len) || addr.ss_family != AF_UNIX) return;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        Voice *voice = [Voice new];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
            char line[16386];
            while (fgets(line,sizeof(line),stdin)) {
                @autoreleasepool {
                    NSData *data = [NSData dataWithBytes:line length:strlen(line)];
                    NSDictionary *msg = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
                    if (![msg isKindOfClass:NSDictionary.class]) _exit(1);
                    dispatch_sync(dispatch_get_main_queue(), ^{ [voice command:msg]; });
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
