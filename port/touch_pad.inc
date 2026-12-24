#pragma mark - Round 4 pad: six punch buttons, block, and a layout the player can change

// Where a control sits when nothing was saved: distance in points from an edge of the safe area.
struct R4Spot {
  int side;       // -1 left, 0 centre, 1 right
  int from;       // -1 top, 1 bottom
  float x, y;     // centre of the control
  float w, h;
};
enum R4Kind { kStick, kFlick, kRawStick, kPunchKey, kAxisKey, kButtonKey, kDirection };
extern std::atomic<bool> r4_knockdown;  // round4_hooks.inc: a boxer is down, the referee counts
enum R4Page { kRing = 1, kMenu = 2 };
struct R4Control {
  const char* id;
  NSString* title;
  NSString* sub;
  int kind, code;  // R4Punch, axis or button
  int pages;
  int style;       // 0 always, 1 six buttons only, 2 flick only, 3 while the right stick is out (in place of 1 and 2)
  uint32_t color;
  R4Spot spot;
};

static const std::vector<R4Control>& R4Controls() {
  static const uint32_t blue = 0x4AA8FF, red = 0xFF4B4B, gold = 0xF5C542, steel = 0xC7D1E0, green = 0x3DDB6B;
  static const std::vector<R4Control> list = {
      {"move", @"เดิน", nil, kStick, 0, kRing, 0, steel, {-1, 1, 96, 92, 150, 150}},
      // Left hand in the left column, right hand in the right one; straights on top, uppercuts below.
      {"ls", @"ตรง", @"ซ้าย", kPunchKey, kLeftStraight, kRing, 1, blue, {1, 1, 116, 182, 64, 64}},
      {"rs", @"ตรง", @"ขวา", kPunchKey, kRightStraight, kRing, 1, red, {1, 1, 42, 182, 64, 64}},
      {"lh", @"ฮุก", @"ซ้าย", kPunchKey, kLeftHook, kRing, 1, blue, {1, 1, 116, 110, 64, 64}},
      {"rh", @"ฮุก", @"ขวา", kPunchKey, kRightHook, kRing, 1, red, {1, 1, 42, 110, 64, 64}},
      {"lu", @"เสย", @"ซ้าย", kPunchKey, kLeftUppercut, kRing, 1, blue, {1, 1, 116, 38, 64, 64}},
      {"ru", @"เสย", @"ขวา", kPunchKey, kRightUppercut, kRing, 1, red, {1, 1, 42, 38, 64, 64}},
      {"flick", @"หมัด", nil, kFlick, 0, kRing, 2, red, {1, 1, 84, 86, 150, 150}},
      // The right stick as it is, no punches read out of it: getting up after a knockdown takes both sticks.
      {"getup", @"ลุก", nil, kRawStick, 0, kRing, 3, gold, {1, 1, 92, 104, 176, 176}},
      {"rt", @"กัน", @"กดค้าง", kAxisKey, kFNCAxisTriggerRight, kRing, 0, gold, {1, 1, 204, 48, 82, 82}},
      {"rb", @"หนัก", @"RB", kButtonKey, kFNCButtonRB, kRing, 0, steel, {1, 1, 196, 126, 56, 56}},
      {"lt", @"ลำตัว", @"LT", kAxisKey, kFNCAxisTriggerLeft, kRing, 0, steel, {1, 1, 196, 190, 56, 56}},
      {"lb", @"LB", nil, kButtonKey, kFNCButtonLB, kRing, 0, steel, {-1, -1, 34, 28, 60, 34}},
      {"r_x", @"X", nil, kButtonKey, kFNCButtonX, kRing, 0, blue, {1, -1, 156, 28, 40, 40}},
      {"r_y", @"Y", nil, kButtonKey, kFNCButtonY, kRing, 0, gold, {1, -1, 110, 28, 40, 40}},
      {"r_b", @"B", nil, kButtonKey, kFNCButtonB, kRing, 0, red, {1, -1, 64, 28, 40, 40}},
      {"r_a", @"A", nil, kButtonKey, kFNCButtonA, kRing, 0, green, {1, -1, 18, 28, 40, 40}},

      {"up", @"▲\uFE0E", nil, kButtonKey, kFNCButtonDPadUp, kMenu, 0, gold, {-1, 1, 96, 152, 62, 62}},
      {"down", @"▼\uFE0E", nil, kButtonKey, kFNCButtonDPadDown, kMenu, 0, gold, {-1, 1, 96, 40, 62, 62}},
      {"left", @"◀\uFE0E", nil, kButtonKey, kFNCButtonDPadLeft, kMenu, 0, gold, {-1, 1, 38, 96, 62, 62}},
      {"right", @"▶\uFE0E", nil, kButtonKey, kFNCButtonDPadRight, kMenu, 0, gold, {-1, 1, 154, 96, 62, 62}},
      {"m_a", @"A", @"ตกลง", kButtonKey, kFNCButtonA, kMenu, 0, green, {1, 1, 98, 40, 70, 70}},
      {"m_b", @"B", @"กลับ", kButtonKey, kFNCButtonB, kMenu, 0, red, {1, 1, 38, 98, 62, 62}},
      {"m_x", @"X", nil, kButtonKey, kFNCButtonX, kMenu, 0, blue, {1, 1, 158, 98, 62, 62}},
      {"m_y", @"Y", nil, kButtonKey, kFNCButtonY, kMenu, 0, gold, {1, 1, 98, 156, 62, 62}},
      {"m_lb", @"LB", nil, kButtonKey, kFNCButtonLB, kMenu, 0, steel, {-1, -1, 34, 28, 64, 36}},
      {"m_lt", @"LT", nil, kAxisKey, kFNCAxisTriggerLeft, kMenu, 0, steel, {-1, -1, 108, 28, 64, 36}},
      {"m_rt", @"RT", nil, kAxisKey, kFNCAxisTriggerRight, kMenu, 0, steel, {1, -1, 108, 28, 64, 36}},
      {"m_rb", @"RB", nil, kButtonKey, kFNCButtonRB, kMenu, 0, steel, {1, -1, 34, 28, 64, 36}},
      {"back", @"BACK", nil, kButtonKey, kFNCButtonBack, kMenu, 0, steel, {0, -1, -118, 18, 62, 30}},
      {"start", @"START", nil, kButtonKey, kFNCButtonStart, kRing | kMenu, 0, gold, {0, -1, 118, 18, 62, 30}},
  };
  return list;
}

static UIColor* R4Color(uint32_t rgb, CGFloat alpha) {
  return [UIColor colorWithRed:((rgb >> 16) & 255) / 255.0 green:((rgb >> 8) & 255) / 255.0 blue:(rgb & 255) / 255.0 alpha:alpha];
}

// "ลำตัว" and "หนัก" can be held, or tapped: then the next punch is a body or a power punch.
static bool g_r4_next_body = false, g_r4_next_power = false;
static void (^g_r4_next_changed)(void) = nil;

static void R4_Throw(int punch) {
  const bool body = g_r4_next_body, power = g_r4_next_power;
  g_r4_next_body = g_r4_next_power = false;
  if (!body && !power) {
    R4_Punch(punch);
    return;
  }
  if (g_r4_next_changed) g_r4_next_changed();
  if (body) FNC_SendAxis(kFNCAxisTriggerLeft, 32767);
  if (power) FNC_SendButton(kFNCButtonRB, true);
  const int hold = R4_HoldMs();
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, int64_t(hold) * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
    R4_Punch(punch);
  });
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, int64_t(hold) * 5 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
    if (body) FNC_SendAxis(kFNCAxisTriggerLeft, 0);
    if (power) FNC_SendButton(kFNCButtonRB, false);
  });
}

@interface R4Key : UIView
@property(nonatomic, assign) BOOL armed;
- (instancetype)initWithControl:(const R4Control*)control;
- (void)letGo;
@end

@implementation R4Key {
  const R4Control* _control;
  UILabel* _title;
  UILabel* _sub;
  BOOL _down;
  CFTimeInterval _since;
}

- (instancetype)initWithControl:(const R4Control*)control {
  self = [super initWithFrame:CGRectZero];
  if (self) {
    _control = control;
    self.layer.borderWidth = 2;
    _title = [[UILabel alloc] init];
    _title.text = control->title;
    _title.textColor = UIColor.whiteColor;
    _title.textAlignment = NSTextAlignmentCenter;
    _title.adjustsFontSizeToFitWidth = YES;
    [self addSubview:_title];
    if (control->sub) {
      _sub = [[UILabel alloc] init];
      _sub.text = control->sub;
      _sub.textColor = R4Color(control->color, 1);
      _sub.textAlignment = NSTextAlignmentCenter;
      _sub.adjustsFontSizeToFitWidth = YES;
      [self addSubview:_sub];
    }
    [self paint];
  }
  return self;
}

- (void)paint {
  const BOOL lit = _down || _armed;
  self.backgroundColor = lit ? R4Color(_control->color, 0.55) : [UIColor colorWithWhite:0.05 alpha:0.45];
  self.layer.borderColor = R4Color(_control->color, lit ? 1.0 : 0.75).CGColor;
}

- (void)setArmed:(BOOL)armed {
  _armed = armed;
  [self paint];
}

- (void)layoutSubviews {
  [super layoutSubviews];
  const CGFloat w = self.bounds.size.width, h = self.bounds.size.height;
  self.layer.cornerRadius = MIN(w, h) / 2;
  _title.font = [UIFont systemFontOfSize:MIN(h * (_sub ? 0.32 : 0.42), 26) weight:UIFontWeightHeavy];
  _sub.font = [UIFont systemFontOfSize:MIN(h * 0.20, 15) weight:UIFontWeightBold];
  _title.frame = _sub ? CGRectMake(4, h * 0.16, w - 8, h * 0.42) : CGRectInset(self.bounds, 4, 2);
  _sub.frame = CGRectMake(6, h * 0.55, w - 12, h * 0.28);
}

- (BOOL)pointInside:(CGPoint)point withEvent:(UIEvent*)event {
  return CGRectContainsPoint(CGRectInset(self.bounds, -5, -5), point);
}

- (void)send:(BOOL)down {
  if (_down == down) return;
  _down = down;
  [self paint];
  if (_control->kind == kPunchKey) {
    if (down) R4_Throw(_control->code);
  } else if (_control->kind == kAxisKey) {
    FNC_SendAxis(_control->code, down ? 32767 : 0);
  } else {
    FNC_SendButton(_control->code, down);
  }
}

- (void)letGo {
  [self send:NO];
  self.armed = NO;
}

- (void)touchesBegan:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  _since = CACurrentMediaTime();
  [self send:YES];
}

- (void)touchesEnded:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  [self send:NO];
  const BOOL body = strcmp(_control->id, "lt") == 0, power = strcmp(_control->id, "rb") == 0;
  if ((body || power) && CACurrentMediaTime() - _since < 0.3) {
    bool& next = body ? g_r4_next_body : g_r4_next_power;
    next = !next;
    self.armed = next;
  }
}

- (void)touchesCancelled:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  [self send:NO];
}
@end

static NSString* R4LayoutPath() {
  NSString* documents = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;
  return [documents stringByAppendingPathComponent:@"touch_layout.json"];
}

@interface FNCVirtualControllerOverlay : UIView
@property(nonatomic, assign) BOOL menuNavigationMode;
@property(nonatomic, assign) BOOL editing;
@property(nonatomic, copy) void (^finished)(void);   // set by the launcher's editor
@end

@implementation FNCVirtualControllerOverlay {
  NSMutableDictionary<NSString*, UIView*>* _views;
  NSMutableDictionary* _saved;     // id -> {x, y: centre as a part of the view, s: size}, "alpha"
  UIButton* _page;
  UIButton* _edit;
  UIButton* _stick;                // right stick in place of the punches, by hand
  NSTimer* _watch;
  BOOL _stickByHand, _down;
  CFTimeInterval _downSeen;
  UIView* _panel;
  UISlider* _size;
  UISlider* _alpha;
  UILabel* _name;
  NSString* _picked;
  UITouch* _drag;
  CGPoint _dragOffset;
}

- (instancetype)initWithFrame:(CGRect)frame {
  self = [super initWithFrame:frame];
  if (!self) return self;
  self.multipleTouchEnabled = YES;
  self.backgroundColor = UIColor.clearColor;
  _views = [NSMutableDictionary dictionary];
  _saved = [NSMutableDictionary dictionary];
  NSData* data = [NSData dataWithContentsOfFile:R4LayoutPath()];
  id read = data ? [NSJSONSerialization JSONObjectWithData:data options:NSJSONReadingMutableContainers error:nil] : nil;
  if ([read isKindOfClass:NSMutableDictionary.class]) _saved = read;

  for (const R4Control& c : R4Controls()) {
    UIView* view = nil;
    if (c.kind == kStick || c.kind == kFlick || c.kind == kRawStick) {
      view = [[FNCThumbstickView alloc] initWithTitle:c.title
                                                axisX:c.kind == kStick ? kFNCAxisLeftX : kFNCAxisRightX
                                                axisY:c.kind == kStick ? kFNCAxisLeftY : kFNCAxisRightY
                                          clickButton:c.kind == kStick ? kFNCButtonLStick : kFNCButtonRStick
                                           themeColor:R4Color(c.color, 1)
                                         isPunchStick:c.kind == kFlick];
    } else {
      view = [[R4Key alloc] initWithControl:&c];
    }
    _views[@(c.id)] = view;
    [self addSubview:view];
  }
  _page = [self pill:@"" action:@selector(turnPage)];
  _edit = [self pill:@"ปรับปุ่ม" action:@selector(startEditing)];
  _stick = [self pill:@"ก้านขวา" action:@selector(turnStick)];
  [self addSubview:_page];
  [self addSubview:_edit];
  [self addSubview:_stick];
  __weak FNCVirtualControllerOverlay* weak = self;
  g_r4_next_changed = ^{
    FNCVirtualControllerOverlay* pad = weak;
    if (!pad) return;
    ((R4Key*)pad->_views[@"lt"]).armed = g_r4_next_body;
    ((R4Key*)pad->_views[@"rb"]).armed = g_r4_next_power;
  };
  return self;
}

- (UIButton*)pill:(NSString*)title action:(SEL)action {
  UIButton* button = [UIButton buttonWithType:UIButtonTypeSystem];
  [button setTitle:title forState:UIControlStateNormal];
  [button setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
  button.titleLabel.font = [UIFont systemFontOfSize:13 weight:UIFontWeightBold];
  button.backgroundColor = [UIColor colorWithWhite:0.08 alpha:0.7];
  button.layer.cornerRadius = 15;
  button.layer.borderWidth = 1;
  button.layer.borderColor = R4Color(0xF5C542, 0.6).CGColor;
  [button addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
  return button;
}

- (NSMutableDictionary*)entry:(NSString*)key {
  id entry = _saved[key];
  if ([entry isKindOfClass:NSMutableDictionary.class]) return entry;
  return nil;
}

- (CGFloat)sizeOf:(NSString*)key {
  const CGFloat s = [[self entry:key][@"s"] doubleValue];
  return s >= 0.5 && s <= 2.0 ? s : 1.0;
}

- (CGFloat)opacity {
  const CGFloat a = [_saved[@"alpha"] isKindOfClass:NSNumber.class] ? [_saved[@"alpha"] doubleValue] : 0.9;
  return MIN(MAX(a, 0.15), 1.0);
}

- (void)layoutSubviews {
  [super layoutSubviews];
  const CGFloat W = self.bounds.size.width, H = self.bounds.size.height;
  if (W < 1 || H < 1) return;
  const UIEdgeInsets safe = self.safeAreaInsets;
  const CGFloat left = MAX(safe.left - 12, 14), right = MAX(safe.right - 12, 14);
  const CGFloat top = MAX(safe.top, 8), bottom = MAX(safe.bottom - 6, 10);
  const int page = _menuNavigationMode ? kMenu : kRing;
  const int style = (_stickByHand || _down) && !_editing ? 3 : g_boxing_style == 0 ? 2 : 1;
  for (const R4Control& c : R4Controls()) {
    NSString* key = @(c.id);
    UIView* view = _views[key];
    view.hidden = !(c.pages & page) || (c.style && c.style != style);
    if (c.pages & kRing && c.style == 3 && _editing) view.hidden = YES;
    view.alpha = self.opacity;
    view.userInteractionEnabled = !_editing;
    const R4Spot& p = c.spot;
    const CGFloat s = [self sizeOf:key];
    CGPoint centre = CGPointMake(p.side < 0 ? left + p.x : p.side > 0 ? W - right - p.x : W / 2 + p.x,
                                 p.from < 0 ? top + p.y : H - bottom - p.y);
    NSDictionary* saved = [self entry:key];
    if (saved[@"x"] && saved[@"y"]) {
      centre = CGPointMake([saved[@"x"] doubleValue] * W, [saved[@"y"] doubleValue] * H);
    }
    const CGFloat w = p.w * s, h = p.h * s;
    centre.x = MIN(MAX(centre.x, w / 2), MAX(W - w / 2, w / 2));
    centre.y = MIN(MAX(centre.y, h / 2), MAX(H - h / 2, h / 2));
    view.bounds = CGRectMake(0, 0, w, h);
    view.center = centre;
    view.layer.shadowOpacity = _editing && [key isEqualToString:_picked] ? 1 : 0;
    view.layer.shadowColor = UIColor.whiteColor.CGColor;
    view.layer.shadowRadius = 10;
    view.layer.shadowOffset = CGSizeZero;
  }
  [_page setTitle:_menuNavigationMode ? @"หน้าเมนู ⇄" : @"หน้าชก ⇄" forState:UIControlStateNormal];
  _page.frame = CGRectMake(W / 2 - 82, top + 3, 88, 30);
  _edit.frame = CGRectMake(W / 2 + 10, top + 3, 72, 30);
  _page.alpha = _edit.alpha = MAX(self.opacity, 0.45);
  _edit.hidden = _editing;
  _stick.frame = CGRectMake(W / 2 - 160, top + 3, 72, 30);
  _stick.alpha = _page.alpha;
  _stick.hidden = _editing || _menuNavigationMode;
  _stick.backgroundColor = _stickByHand || _down ? R4Color(0xC8961E, 0.9) : [UIColor colorWithWhite:0.08 alpha:0.7];
  _panel.frame = CGRectMake(W / 2 - 165, top + 42, 330, 128);
}

- (void)releaseAll {
  for (NSString* key in _views) {
    UIView* view = _views[key];
    if ([view isKindOfClass:R4Key.class]) [(R4Key*)view letGo];
    else if (SDL_WasInit(SDL_INIT_JOYSTICK)) [(FNCThumbstickView*)view resetStick];   // not in the launcher's editor
  }
  g_r4_next_body = g_r4_next_power = false;
}

- (void)turnPage {
  [self releaseAll];
  _picked = nil;
  _menuNavigationMode = !_menuNavigationMode;
  r4_menu_page.store(_menuNavigationMode, std::memory_order_relaxed);
  [self showPicked];
  [self setNeedsLayout];
}

#pragma mark The right stick for getting up

- (void)didMoveToWindow {
  [super didMoveToWindow];
  [_watch invalidate];
  _watch = nil;
  if (!self.window || _finished) return;   // not in the launcher's editor
  __weak FNCVirtualControllerOverlay* weak = self;
  _watch = [NSTimer scheduledTimerWithTimeInterval:0.1 repeats:YES block:^(NSTimer* timer) {
    FNCVirtualControllerOverlay* pad = weak;
    if (!pad) [timer invalidate];
    else [pad lookForKnockdown];
  }];
}

- (void)lookForKnockdown {
  const CFTimeInterval now = CACurrentMediaTime();
  const bool counting = r4_knockdown.load(std::memory_order_relaxed);
  if (counting) _downSeen = now;
  const BOOL down = counting || (_down && now - _downSeen < 0.7);   // no punch from a thumb still on the stick
  if (down == _down) return;
  [self letGoOfRightHand];
  _down = down;
  [self setNeedsLayout];
}

- (void)turnStick {
  [self letGoOfRightHand];
  _stickByHand = !_stickByHand;
  [self setNeedsLayout];
}

// What is about to be hidden is let go; the left stick stays in the hand.
- (void)letGoOfRightHand {
  for (const R4Control& c : R4Controls()) {
    if (!c.style) continue;
    UIView* view = _views[@(c.id)];
    if ([view isKindOfClass:R4Key.class]) [(R4Key*)view letGo];
    else if (!view.hidden && SDL_WasInit(SDL_INIT_JOYSTICK)) [(FNCThumbstickView*)view resetStick];
  }
}

#pragma mark Changing the layout

- (UISlider*)slider:(CGFloat)low to:(CGFloat)high at:(CGFloat)y title:(NSString*)title action:(SEL)action {
  UILabel* label = [[UILabel alloc] initWithFrame:CGRectMake(12, y, 74, 30)];
  label.text = title;
  label.textColor = UIColor.whiteColor;
  label.font = [UIFont systemFontOfSize:13 weight:UIFontWeightSemibold];
  [_panel addSubview:label];
  UISlider* slider = [[UISlider alloc] initWithFrame:CGRectMake(88, y, 230, 30)];
  slider.minimumValue = float(low);
  slider.maximumValue = float(high);
  slider.tintColor = R4Color(0xF5C542, 1);
  [slider addTarget:self action:action forControlEvents:UIControlEventValueChanged];
  [_panel addSubview:slider];
  return slider;
}

- (void)startEditing {
  if (_editing) return;
  [self releaseAll];
  _editing = YES;
  _picked = nil;
  _panel = [[UIView alloc] initWithFrame:CGRectZero];
  _panel.backgroundColor = [UIColor colorWithWhite:0.07 alpha:0.94];
  _panel.layer.cornerRadius = 14;
  _name = [[UILabel alloc] initWithFrame:CGRectMake(12, 6, 170, 30)];
  _name.textColor = R4Color(0xF5C542, 1);
  _name.font = [UIFont systemFontOfSize:13 weight:UIFontWeightBold];
  _name.adjustsFontSizeToFitWidth = YES;
  [_panel addSubview:_name];
  UIButton* reset = [self pill:@"คืนค่า" action:@selector(resetLayout)];
  reset.frame = CGRectMake(186, 6, 62, 30);
  [_panel addSubview:reset];
  UIButton* done = [self pill:@"เสร็จ" action:@selector(finishEditing)];
  done.frame = CGRectMake(256, 6, 62, 30);
  done.backgroundColor = R4Color(0xC8961E, 1);
  [_panel addSubview:done];
  _size = [self slider:0.6 to:1.8 at:46 title:@"ขนาดปุ่ม" action:@selector(sizeChanged)];
  _alpha = [self slider:0.15 to:1.0 at:86 title:@"ความชัด" action:@selector(alphaChanged)];
  _alpha.value = float(self.opacity);
  [self addSubview:_panel];
  [self showPicked];
  [self setNeedsLayout];
}

- (void)showPicked {
  if (!_editing) return;
  NSString* title = nil;
  for (const R4Control& c : R4Controls()) {
    if ([@(c.id) isEqualToString:_picked]) title = c.sub ? [NSString stringWithFormat:@"%@ (%@)", c.title, c.sub] : c.title;
  }
  _name.text = title ? [@"ปุ่ม: " stringByAppendingString:title] : @"ลากปุ่มเพื่อย้าย แตะเพื่อเลือก";
  _size.enabled = title != nil;
  _size.value = title ? float([self sizeOf:_picked]) : 1.0f;
}

- (void)store:(NSString*)key values:(NSDictionary*)values {
  NSMutableDictionary* entry = [self entry:key];
  if (!entry) {
    entry = [NSMutableDictionary dictionary];
    _saved[key] = entry;
  }
  [entry addEntriesFromDictionary:values];
}

- (void)sizeChanged {
  if (!_picked) return;
  [self store:_picked values:@{@"s" : @(_size.value)}];
  [self setNeedsLayout];
}

- (void)alphaChanged {
  _saved[@"alpha"] = @(_alpha.value);
  [self setNeedsLayout];
}

- (void)resetLayout {
  [_saved removeAllObjects];
  _picked = nil;
  _alpha.value = float(self.opacity);
  [self showPicked];
  [self setNeedsLayout];
}

- (void)finishEditing {
  NSData* data = [NSJSONSerialization dataWithJSONObject:_saved options:0 error:nil];
  [data writeToFile:R4LayoutPath() atomically:YES];
  _editing = NO;
  _drag = nil;
  _picked = nil;
  [_panel removeFromSuperview];
  _panel = nil;
  [self setNeedsLayout];
  if (_finished) _finished();
}

- (void)touchesBegan:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  if (!_editing || _drag) return;
  UITouch* touch = touches.anyObject;
  const CGPoint at = [touch locationInView:self];
  NSString* best = nil;
  CGFloat nearest = 1e9;
  for (NSString* key in _views) {
    UIView* view = _views[key];
    if (view.hidden || !CGRectContainsPoint(CGRectInset(view.frame, -6, -6), at)) continue;
    const CGFloat distance = hypot(view.center.x - at.x, view.center.y - at.y);
    if (distance < nearest) {
      nearest = distance;
      best = key;
    }
  }
  if (!best) return;
  _drag = touch;
  _picked = best;
  _dragOffset = CGPointMake(_views[best].center.x - at.x, _views[best].center.y - at.y);
  [self showPicked];
  [self setNeedsLayout];
}

- (void)touchesMoved:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  if (!_drag || ![touches containsObject:_drag] || !_picked) return;
  const CGPoint at = [_drag locationInView:self];
  const CGFloat W = MAX(self.bounds.size.width, 1), H = MAX(self.bounds.size.height, 1);
  [self store:_picked values:@{@"x" : @((at.x + _dragOffset.x) / W), @"y" : @((at.y + _dragOffset.y) / H)}];
  [self setNeedsLayout];
}

- (void)touchesEnded:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  if ([touches containsObject:_drag]) _drag = nil;
}

- (void)touchesCancelled:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
  if ([touches containsObject:_drag]) _drag = nil;
}
@end

@interface R4LayoutController : UIViewController
@end
@implementation R4LayoutController {
  FNCVirtualControllerOverlay* _pad;
}
- (UIInterfaceOrientationMask)supportedInterfaceOrientations {
  return UIInterfaceOrientationMaskLandscape;
}
- (BOOL)prefersStatusBarHidden {
  return YES;
}
- (void)viewDidLoad {
  [super viewDidLoad];
  self.view.backgroundColor = [UIColor colorWithRed:0.09 green:0.07 blue:0.11 alpha:1];
  _pad = [[FNCVirtualControllerOverlay alloc] initWithFrame:self.view.bounds];
  _pad.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
  __weak UIViewController* weak = self;
  _pad.finished = ^{ [weak dismissViewControllerAnimated:YES completion:nil]; };
  [self.view addSubview:_pad];
  [_pad startEditing];
}
@end

