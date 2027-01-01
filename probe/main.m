// Local AppKit event receiver. Only events delivered to its own views are logged.
// No device access, event synthesis, system-wide input hooks or network access.
#import <Cocoa/Cocoa.h>

static FILE *logfile;
static void record(NSString *msg) {
    fprintf(logfile, "%.5f %s\n", NSProcessInfo.processInfo.systemUptime, msg.UTF8String);
    fflush(logfile);
}
@interface Probe : NSView
@property NSString *label;
@property NSString *guide;
@property NSUInteger downs, ups;
@property NSMutableSet<NSString *> *held;
@property NSString *lastKey;
@property CGFloat offset, zoom, angle, dx, dy;
@property NSUInteger scrolls, magnifications, clicks, moves;
@end
@implementation Probe
- (BOOL)acceptsFirstResponder {
    return YES;
}
// Only the focused test view, only named test positions. Never log text or repeats.
- (void)testKey:(NSEvent *)e down:(BOOL)down {
    if (![self.guide containsString:@"[keys]"] || e.isARepeat)
        return;
    NSString *position = @{
        @0 : @"A",
        @1 : @"S",
        @2 : @"D",
        @3 : @"F",
        @5 : @"G",
        @12 : @"Q",
        @13 : @"W",
        @14 : @"E",
        @15 : @"R",
        @17 : @"T",
        @6 : @"Z",
        @7 : @"X",
        @8 : @"C",
        @9 : @"V",
        @11 : @"B",
        @18 : @"1",
        @19 : @"2",
        @20 : @"3",
        @21 : @"4",
        @23 : @"5",
        @48 : @"Tab",
        @49 : @"Space",
        @16 : @"Y", @32 : @"U", @34 : @"I", @31 : @"O", @35 : @"P", @51 : @"⌫",
        @4 : @"H", @38 : @"J", @40 : @"K", @37 : @"L", @41 : @";", @39 : @"'",
        @45 : @"N", @46 : @"M", @43 : @",", @47 : @".", @44 : @"/", @53 : @"Esc",
        @36 : @"Enter", @22 : @"6", @26 : @"7", @28 : @"8", @25 : @"9", @29 : @"0"
    }[@(e.keyCode)];
    if (!position)
        return;
    NSString *numberCap =
        @{@18 : @"Q", @19 : @"W", @20 : @"E", @21 : @"R", @23 : @"T", @22 : @"Y", @26 : @"U", @28 : @"I", @25 : @"O", @29 : @"P"}[@(e.keyCode)];
    NSString *cap = numberCap ?: position;
    NSString *layer = (e.modifierFlags & NSEventModifierFlagShift) ? @"Raise" : @"Lower";
    if (down) {
        self.downs++;
        [self.held addObject:cap];
        if (numberCap != nil)
            [self.held addObject:layer];
        self.lastKey = numberCap != nil
                           ? [NSString stringWithFormat:@"%@%@  ·  %@ + %@", [layer isEqualToString:@"Raise"] ? @"Shift + " : @"", position, layer, cap]
                           : (e.modifierFlags & NSEventModifierFlagShift
                                  ? [@"Shift + " stringByAppendingString:position]
                                  : position);
    } else {
        self.ups++;
        [self.held removeObject:cap];
        if (numberCap != nil) {
            [self.held removeObject:@"Lower"];
            [self.held removeObject:@"Raise"];
        }
    }
    if (![self.guide hasPrefix:@"[keys] Key map"])
        record([NSString stringWithFormat:@"%@ key-%@ %@ shift=%d", self.label,
                                          down ? @"down" : @"up", position,
                                          !!(e.modifierFlags & NSEventModifierFlagShift)]);
    self.needsDisplay = YES;
}
- (void)keyDown:(NSEvent *)e {
    [self testKey:e down:YES];
}
- (void)keyUp:(NSEvent *)e {
    [self testKey:e down:NO];
}
- (void)flagsChanged:(NSEvent *)e {
    if (![self.guide containsString:@"[keys]"])
        return;
    NSString *mod = @{@56 : @"Shift", @59 : @"Ctrl", @55 : @"⌘", @61 : @"Alt"}[@(e.keyCode)];
    if (!mod)
        return;
    NSUInteger mask = e.keyCode == 56   ? NSEventModifierFlagShift
                      : e.keyCode == 59 ? NSEventModifierFlagControl
                      : e.keyCode == 61 ? NSEventModifierFlagOption : NSEventModifierFlagCommand;
    if (e.modifierFlags & mask) {
        [self.held addObject:mod];
        self.lastKey = mod;
    } else
        [self.held removeObject:mod];
    self.needsDisplay = YES;
    if (e.keyCode == 56 && ![self.guide hasPrefix:@"[keys] Key map"])
        record([NSString stringWithFormat:@"%@ shift %d", self.label,
            !!(e.modifierFlags & NSEventModifierFlagShift)]);
}
- (void)mouseMoved:(NSEvent *)e {
    self.dx += e.deltaX;
    self.dy += e.deltaY;
    self.moves++;
    self.needsDisplay = YES;
}
- (void)mouseDown:(NSEvent *)e {
    self.clicks++;
    record([self.label stringByAppendingString:@" click-down"]);
    self.needsDisplay = YES;
}
- (void)mouseUp:(NSEvent *)e {
    record([self.label stringByAppendingString:@" click-up"]);
}
- (void)rotateWithEvent:(NSEvent *)e {
    self.angle += e.rotation;
    record([NSString
        stringWithFormat:@"%@ rotate %.4f %lu", self.label, e.rotation, (unsigned long)e.phase]);
    self.needsDisplay = YES;
}
- (void)scrollWheel:(NSEvent *)e {
    self.offset += e.scrollingDeltaY;
    self.scrolls++;
    record([NSString stringWithFormat:@"%@ scroll %.5f %lu %lu %d %.4f", self.label,
                                      e.scrollingDeltaY, (unsigned long)e.phase,
                                      (unsigned long)e.momentumPhase, e.hasPreciseScrollingDeltas,
                                      self.offset]);
    self.needsDisplay = YES;
}
- (void)magnifyWithEvent:(NSEvent *)e {
    self.zoom = MAX(0.1, MIN(10., self.zoom * (1 + e.magnification)));
    self.magnifications++;
    record([NSString stringWithFormat:@"%@ magnify %.7f %lu 0 0 %.5f", self.label, e.magnification,
                                      (unsigned long)e.phase, self.zoom]);
    self.needsDisplay = YES;
}
- (void)swipeWithEvent:(NSEvent *)e {
    record([NSString stringWithFormat:@"%@ app-swipe %.3f %.3f", self.label, e.deltaX, e.deltaY]);
}
- (void)drawKeys:(NSRect)b {
    NSArray *caps = @[
        @"Tab",@"Q",@"W",@"E",@"R",@"T", @"Y",@"U",@"I",@"O",@"P",@"⌫",
        @"Ctrl",@"A",@"S",@"D",@"F",@"G", @"H",@"J",@"K",@"L",@";",@"'",
        @"Shift",@"Z",@"X",@"C",@"V",@"B", @"N",@"M",@",",@".",@"/",@"Esc",
        @"⌘",@"Lower",@"Space",@"Enter",@"Raise",@"Alt"
    ];
    CGFloat step = MIN(90, MIN(NSWidth(b) / 13.5, (NSHeight(b) - 225) / 4.8));
    CGFloat x = NSMidX(b) - step * 6.35, y = NSMidY(b) + step;
    NSString *name = self.lastKey ?: @"—";
    NSArray *head = @[
        [NSString stringWithFormat:@"Last key   %@", name],
        [NSString stringWithFormat:@"%lu down    %lu up      ·      %lu scroll    %lu zoom",
                                   self.downs, self.ups, self.scrolls, self.magnifications]
    ];
    for (int i = 0; i < 2; i++) {
        NSDictionary *attrs = @{
            NSFontAttributeName : [NSFont systemFontOfSize:i ? 17 : 32 weight:NSFontWeightSemibold],
            NSForegroundColorAttributeName : i ? NSColor.whiteColor : NSColor.systemMintColor
        };
        [head[i] drawAtPoint:NSMakePoint(NSMidX(b) - [head[i] sizeWithAttributes:attrs].width / 2,
                                         y + step + 42 - i * 28)
              withAttributes:attrs];
    }
    for (NSUInteger i = 0; i < caps.count; i++) {
        NSString *cap = caps[i];
        BOOL held = [self.held containsObject:cap];
        BOOL last = [name hasSuffix:cap];
        NSUInteger column = i % 12 + (i >= 36 ? 3 : 0);
        NSRect rect = NSMakeRect(x + step * (column + (column >= 6 ? .7 : 0)), y - step * (i / 12),
                                 step - 6, step - 6);
        NSBezierPath *tile = [NSBezierPath bezierPathWithRoundedRect:rect xRadius:10 yRadius:10];
        [(held ? NSColor.systemMintColor
               : [NSColor colorWithSRGBRed:.14 green:.18 blue:.29 alpha:1]) setFill];
        [tile fill];
        [(last ? NSColor.systemMintColor : [NSColor colorWithWhite:1 alpha:.17]) setStroke];
        tile.lineWidth = last ? 3 : 1;
        [tile stroke];
        NSDictionary *attrs = @{
            NSFontAttributeName : [NSFont systemFontOfSize:step * (cap.length > 1 ? .21 : .32)
                                                    weight:NSFontWeightSemibold],
            NSForegroundColorAttributeName : held ? NSColor.blackColor : NSColor.whiteColor
        };
        NSSize sz = [cap sizeWithAttributes:attrs];
        [cap drawAtPoint:NSMakePoint(NSMidX(rect) - sz.width / 2, NSMidY(rect) - sz.height / 2)
            withAttributes:attrs];
    }
    NSString *note =
        @"Layer keys are inferred from numbers. Lower + Y sends 6. Avoid Lower + Ctrl.";
    NSDictionary *small = @{
        NSFontAttributeName : [NSFont systemFontOfSize:15],
        NSForegroundColorAttributeName : NSColor.whiteColor
    };
    [note drawAtPoint:NSMakePoint(NSMidX(b) - [note sizeWithAttributes:small].width / 2,
                                  y - 3 * step - 32)
        withAttributes:small];
}
- (void)drawRect:(NSRect)dirty {
    NSRect b = self.bounds;
    BOOL alt = [self.label isEqualToString:@"B"];
    [[NSColor colorWithSRGBRed:alt ? .05 : .09 green:alt ? .19 : .10 blue:alt ? .21 : .21
                         alpha:1] setFill];
    NSRectFill(b);
    CGFloat spacing = MAX(18, 74 * self.zoom);
    NSBezierPath *lines = [NSBezierPath bezierPath];
    for (CGFloat y = fmod(self.offset + NSMidY(b), spacing); y < b.size.height; y += spacing) {
        [lines moveToPoint:NSMakePoint(0, y)];
        [lines lineToPoint:NSMakePoint(b.size.width, y)];
    }
    for (CGFloat x = fmod(NSMidX(b), spacing); x < b.size.width; x += spacing) {
        [lines moveToPoint:NSMakePoint(x, 0)];
        [lines lineToPoint:NSMakePoint(x, b.size.height)];
    }
    [[NSColor colorWithWhite:1 alpha:.10] setStroke];
    [lines stroke];
    if (self.guide.length) {
        NSArray *steps = [self.guide componentsSeparatedByString:@"\n"];
        for (NSUInteger i = 0; i < steps.count; i++) {
            NSDictionary *attrs = @{
                NSFontAttributeName : [NSFont systemFontOfSize:17 weight:NSFontWeightSemibold],
                NSForegroundColorAttributeName : i == 0 ? NSColor.systemMintColor
                                                        : NSColor.whiteColor
            };
            NSSize size = [steps[i] sizeWithAttributes:attrs];
            [steps[i] drawAtPoint:NSMakePoint(NSMidX(b) - size.width / 2, NSHeight(b) - 45 - 27 * i)
                   withAttributes:attrs];
        }
    }
    if ([self.guide containsString:@"[keys]"]) {
        [self drawKeys:b];
        return;
    }
    NSBezierPath *needle = [NSBezierPath bezierPath];
    CGFloat theta = self.angle * M_PI / 180;
    [needle moveToPoint:NSMakePoint(NSMidX(b), NSMidY(b) + 154)];
    [needle relativeLineToPoint:NSMakePoint(38 * cos(theta), 38 * sin(theta))];
    [NSColor.systemMintColor setStroke];
    needle.lineWidth = 4;
    [needle stroke];
    NSArray *rows = @[
        [NSString stringWithFormat:@"TPS43   /   %@     ·     %lu key downs     %lu ups", self.label, self.downs, self.ups],
        [NSString stringWithFormat:@"%.0f pt     %.1f%%", self.offset, 100 * self.zoom],
        [NSString stringWithFormat:@"%lu scroll events      %lu magnify events", self.scrolls,
                                   self.magnifications],
        [NSString stringWithFormat:@"%.1f° rotation     %lu clicks     %lu moves     Δ %.0f, %.0f",
                                   self.angle, self.clicks, self.moves, self.dx, self.dy]
    ];
    for (int i = 0; i < 4; i++) {
        NSDictionary *a = @{
            NSFontAttributeName : [NSFont monospacedDigitSystemFontOfSize:i == 1 ? 56 : 18
                                                                   weight:NSFontWeightMedium],
            NSForegroundColorAttributeName : i == 0 ? NSColor.systemMintColor : NSColor.whiteColor
        };
        NSSize size = [rows[i] sizeWithAttributes:a];
        [rows[i] drawAtPoint:NSMakePoint(NSMidX(b) - size.width / 2,
                                         NSMidY(b) + 76 * (1 - i) - size.height / 2)
              withAttributes:a];
    }
}
@end

@interface App : NSObject <NSApplicationDelegate>
@property NSMutableArray<NSWindow *> *windows;
@end
@implementation App
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    NSURL *dir = NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent;
    logfile =
        fopen([[dir URLByAppendingPathComponent:@"events.log"] fileSystemRepresentation], "w");
    if (!logfile) {
        [NSApp terminate:nil];
        return;
    }
    self.windows = [NSMutableArray array];
    NSScreen *display = NSScreen.mainScreen;
    for (NSScreen *s in NSScreen.screens)
        if (NSPointInRect(NSEvent.mouseLocation, s.frame))
            display = s;
    for (NSString *label in ([NSProcessInfo.processInfo.arguments containsObject:@"--spaces"]
                                 ? @[ @"A", @"B" ]
                                 : @[ @"A" ])) {
        NSUInteger style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                           NSWindowStyleMaskResizable | NSWindowStyleMaskMiniaturizable;
        NSRect frame = [NSWindow contentRectForFrameRect:display.visibleFrame styleMask:style];
        NSWindow *w = [[NSWindow alloc] initWithContentRect:frame
                                                  styleMask:style
                                                    backing:NSBackingStoreBuffered
                                                      defer:NO];
        w.releasedWhenClosed = NO;
        w.acceptsMouseMovedEvents = YES;
        w.title = [@"TPS43 Probe " stringByAppendingString:label];
        w.collectionBehavior = NSWindowCollectionBehaviorFullScreenPrimary;
        Probe *view = [[Probe alloc] initWithFrame:frame];
        view.held = [NSMutableSet set];
        view.label = label;
        view.zoom = 1.0;
        w.contentView = view;
        [w makeFirstResponder:view];
        [self.windows addObject:w];
        [w makeKeyAndOrderFront:nil];
    }
    [NSWorkspace.sharedWorkspace.notificationCenter
        addObserverForName:NSWorkspaceActiveSpaceDidChangeNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *note) {
                  record(@"system active-space-changed");
                }];
    [NSTimer
        scheduledTimerWithTimeInterval:0.025
                               repeats:YES
                                 block:^(NSTimer *t) {
                                   static int prev[2] = {-1, -1};
                                   static NSUInteger ticks = 0;
                                   static NSUInteger moves[2];
                                   ticks++;
                                   NSString *focused = @"none";
                                   int i = 0;
                                   for (NSWindow *w in self.windows) {
                                       BOOL inside =
                                           NSPointInRect(w.mouseLocationOutsideOfEventStream,
                                                         w.contentView.bounds);
                                       BOOL fs = (w.styleMask & NSWindowStyleMaskFullScreen) != 0;
                                       BOOL visible =
                                           (w.occlusionState & NSWindowOcclusionStateVisible) != 0;
                                       BOOL allowShift = [((Probe *)w.contentView).guide hasPrefix:@"[keys]   "];
                                       if (NSApp.active && w.keyWindow && w.onActiveSpace &&
                                           visible && inside && w.firstResponder == w.contentView &&
                                           !w.attachedSheet &&
                                           !(NSEvent.modifierFlags & ((allowShift ? 0 : NSEventModifierFlagShift) |
                                                                      NSEventModifierFlagControl |
                                                                      NSEventModifierFlagCommand |
                                                                      NSEventModifierFlagOption))) {
                                           focused = ((Probe *)w.contentView).label;
                                       }
                                       int current = inside + 2 * w.keyWindow +
                                                     4 * w.onActiveSpace + 8 * fs + 16 * visible;
                                       if (prev[i] != current) {
                                           record([NSString
                                               stringWithFormat:@"%@ state key=%d active=%d "
                                                                @"full=%d visible=%d inside=%d",
                                                                ((Probe *)w.contentView).label,
                                                                w.keyWindow, w.onActiveSpace, fs,
                                                                visible, inside]);
                                           prev[i] = current;
                                       }
                                       Probe *p = (Probe *)w.contentView;
                                       if (ticks % 10 == 0) {
                                           NSString *guide = [NSString
                                               stringWithContentsOfURL:
                                                   [dir URLByAppendingPathComponent:@"guide.txt"]
                                                              encoding:NSUTF8StringEncoding
                                                                 error:nil];
                                           if (guide && ![guide isEqualToString:p.guide]) {
                                               if (![guide containsString:@"[keys]"]) [p.held removeAllObjects];
                                               p.guide = guide;
                                               p.needsDisplay = YES;
                                           }
                                       }
                                       if (ticks % 10 == 0 && p.moves != moves[i]) {
                                           moves[i] = p.moves;
                                           record([NSString
                                               stringWithFormat:@"%@ pointer %lu %.2f %.2f",
                                                                p.label, p.moves, p.dx, p.dy]);
                                       }
                                       i++;
                                   }
                                   NSString *beat = [NSString
                                       stringWithFormat:@"%.6f %@",
                                                        NSDate.date.timeIntervalSince1970, focused];
                                   [beat writeToURL:[dir URLByAppendingPathComponent:@"focus.txt"]
                                         atomically:YES
                                           encoding:NSUTF8StringEncoding
                                              error:nil];
                                 }];
    [NSApp activateIgnoringOtherApps:YES];
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--spaces"]) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC),
                       dispatch_get_main_queue(), ^{
                         if (NSApp.active && self.windows.lastObject.keyWindow)
                             [self.windows.lastObject toggleFullScreen:nil];
                       });
    }
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app {
    return YES;
}
@end
int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        NSMenu *bar = [NSMenu new];
        NSMenuItem *item = [NSMenuItem new];
        NSMenu *menu = [NSMenu new];
        [bar addItem:item];
        [item setSubmenu:menu];
        NSMenuItem *full = [menu addItemWithTitle:@"Toggle Full Screen"
                                           action:@selector(toggleFullScreen:)
                                    keyEquivalent:@"f"];
        full.keyEquivalentModifierMask = NSEventModifierFlagControl | NSEventModifierFlagCommand;
        [menu addItemWithTitle:@"Quit TPS43 Probe" action:@selector(terminate:) keyEquivalent:@"q"];
        app.mainMenu = bar;
        App *delegate = [App new];
        app.delegate = delegate;
        [app run];
    }
    return 0;
}
