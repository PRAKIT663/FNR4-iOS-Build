#pragma once
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import <Security/Security.h>
#import "NarutoIssuer.h"

static NSDictionary *NRItem(NSString *account) {
    return @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService:@"FightNight4/offline/v1",
             (__bridge id)kSecAttrAccount:account};
}

static NSData *NRRead(NSString *account) {
    NSMutableDictionary *q = [NRItem(account) mutableCopy];
    q[(__bridge id)kSecReturnData] = @YES;
    CFTypeRef value = NULL;
    OSStatus s = SecItemCopyMatching((__bridge CFDictionaryRef)q, &value);
    return s == errSecSuccess ? CFBridgingRelease(value) : nil;
}

static BOOL NRSave(NSString *account, NSData *data) {
    NSDictionary *item = NRItem(account);
    NSDictionary *attrs = @{(__bridge id)kSecAttrAccessible:(__bridge id)kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
                            (__bridge id)kSecValueData:data};
    NSMutableDictionary *q = [item mutableCopy];
    [q addEntriesFromDictionary:attrs];
    OSStatus s = SecItemAdd((__bridge CFDictionaryRef)q, NULL);
    if (s == errSecDuplicateItem)
        s = SecItemUpdate((__bridge CFDictionaryRef)item, (__bridge CFDictionaryRef)attrs);
    return s == errSecSuccess;
}

static BOOL NRValid(NSString *device, NSData *signature) {
    if (!device.length || !signature.length) return NO;
    NSData *raw = [[NSData alloc] initWithBase64EncodedString:NR_PUBLIC_KEY options:0];
    NSDictionary *attrs = @{(__bridge id)kSecAttrKeyType:(__bridge id)kSecAttrKeyTypeECSECPrimeRandom,
                            (__bridge id)kSecAttrKeyClass:(__bridge id)kSecAttrKeyClassPublic};
    SecKeyRef key = SecKeyCreateWithData((__bridge CFDataRef)raw, (__bridge CFDictionaryRef)attrs, NULL);
    if (!key) return NO;
    NSData *msg = [[@"Naruto-Storm4-A16/offline/v1/" stringByAppendingString:device] dataUsingEncoding:NSUTF8StringEncoding];
    BOOL ok = SecKeyVerifySignature(key, kSecKeyAlgorithmECDSASignatureMessageX962SHA256,
                                    (__bridge CFDataRef)msg, (__bridge CFDataRef)signature, NULL);
    CFRelease(key);
    return ok;
}

static void NRAfterAlert(UIViewController *alert, void (^done)(void)) {
    dispatch_async(dispatch_get_main_queue(), ^{
        id<UIViewControllerTransitionCoordinator> tc = alert.transitionCoordinator;
        if (tc && [tc animateAlongsideTransition:nil completion:^(id<UIViewControllerTransitionCoordinatorContext> ctx) { done(); }]) return;
        if (alert.presentingViewController) [alert dismissViewControllerAnimated:NO completion:done];
        else done();
    });
}

static NSString *NRInstallation(void) {
    NSData *bytes = NRRead(@"online-installation");
    if (!bytes) {
        uint8_t random[32];
        if (SecRandomCopyBytes(kSecRandomDefault, sizeof(random), random) != errSecSuccess) return nil;
        bytes = [NSData dataWithBytes:random length:sizeof(random)];
        if (!NRSave(@"online-installation", bytes)) return nil;
    }
    if (bytes.length != 32) return nil;
    NSMutableString *token = [NSMutableString stringWithCapacity:64];
    const uint8_t *raw = (const uint8_t *)bytes.bytes;
    for (NSUInteger i = 0; i < bytes.length; i++) [token appendFormat:@"%02x", (unsigned)raw[i]];
    return token;
}

static void NROnline(NSString *code, void (^done)(BOOL, NSString *)) {
    NSString *installation = NRInstallation();
    if (!installation) { done(NO, @"บันทึกข้อมูลเครื่องไม่ได้ กรุณาปลดล็อกเครื่องแล้วลองอีกครั้ง"); return; }
    NSData *receipt = [installation dataUsingEncoding:NSUTF8StringEncoding];
    NSURL *base = [NSURL URLWithString:@"https://dragon-ball-activation.fcprakit02443.workers.dev"];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:[base URLByAppendingPathComponent:code ? @"redeem" : @"check"]];
    request.HTTPMethod = @"POST";
    request.timeoutInterval = 8;
    [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    NSMutableDictionary *body = [@{@"game":@"naruto-storm-4-a16", @"installationToken":installation} mutableCopy];
    if (code) body[@"activationCode"] = code;
    request.HTTPBody = [NSJSONSerialization dataWithJSONObject:body options:0 error:NULL];
    [[[NSURLSession sharedSession] dataTaskWithRequest:request completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        NSInteger status = [response isKindOfClass:NSHTTPURLResponse.class] ? ((NSHTTPURLResponse *)response).statusCode : 0;
        id payload = data.length ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
        id verdict = [payload isKindOfClass:NSDictionary.class] ? payload[@"allowed"] : nil;
        BOOL approved = NO;
        NSString *message = @"ตรวจสิทธิ์ไม่ได้ กรุณาต่ออินเทอร์เน็ตแล้วลองอีกครั้ง";
        if (!error && status == 200 && [verdict isEqual:@YES]) {
            approved = NRSave(@"online-approval", receipt);
            message = @"บันทึกสิทธิ์ไม่สำเร็จ กรุณาลองอีกครั้ง";
        } else if (!code && [error.domain isEqualToString:NSURLErrorDomain] &&
                   (error.code == NSURLErrorNotConnectedToInternet || error.code == NSURLErrorNetworkConnectionLost || error.code == NSURLErrorTimedOut)) {
            approved = [NRRead(@"online-approval") isEqualToData:receipt];
        } else if (!error && [verdict isEqual:@NO] && status == (code ? 403 : 200)) {
            if (!code) SecItemDelete((__bridge CFDictionaryRef)NRItem(@"online-approval"));
            message = code ? @"รหัสใช้กับเครื่องนี้ไม่ได้ กรุณาตรวจรหัสเปิดใช้งาน" : @"ต่ออินเทอร์เน็ตครั้งแรก แล้ววางรหัสเปิดใช้งานที่ได้รับ";
        }
        dispatch_async(dispatch_get_main_queue(), ^{ done(approved, message); });
    }] resume];
}

static void NRPrompt(UIViewController *vc, NSString *device, NSString *status, void (^allow)(void)) {
    UIViewController *alert = [UIViewController new];
    alert.modalPresentationStyle = UIModalPresentationFullScreen;
    UIView *v = alert.view;
    v.backgroundColor = [UIColor colorWithRed:0.05 green:0.03 blue:0.07 alpha:1];
    CAGradientLayer *wash = [CAGradientLayer layer];
    wash.colors = @[(id)[UIColor colorWithRed:0.05 green:0.03 blue:0.07 alpha:1].CGColor,
                    (id)[UIColor colorWithRed:0.30 green:0.05 blue:0.07 alpha:1].CGColor];
    wash.startPoint = CGPointMake(0, 0); wash.endPoint = CGPointMake(1, 1);
    wash.frame = CGRectMake(0, 0, 4000, 4000);
    [v.layer insertSublayer:wash atIndex:0];
    UIColor *gold = [UIColor colorWithRed:0.96 green:0.78 blue:0.26 alpha:1];
    NSString *artPath = [NSBundle.mainBundle pathForResource:@"r4-activation" ofType:@"png"];
    UIImage *image = artPath ? [UIImage imageWithContentsOfFile:artPath] : nil;
    UIImageView *art = [[UIImageView alloc] initWithImage:image];
    art.contentMode = UIViewContentModeScaleAspectFit;
    art.translatesAutoresizingMaskIntoConstraints = NO;
    [v addSubview:art];
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    scroll.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    [v addSubview:scroll];
    UIStackView *stack = [UIStackView new];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 8;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [scroll addSubview:stack];
    UILabel *(^label)(NSString *, CGFloat) = ^UILabel *(NSString *s, CGFloat size) {
        UILabel *l = [UILabel new];
        l.text = s;
        l.font = [UIFont systemFontOfSize:size weight:size > 20 ? UIFontWeightBold : UIFontWeightMedium];
        l.textColor = UIColor.whiteColor;
        l.numberOfLines = 0;
        [stack addArrangedSubview:l];
        return l;
    };
    label(@"Fight Night Round 4", 30).textColor = gold;
    label(@"เปิดใช้งานเกม", 22);
    label(@"กรอกรหัสเปิดใช้งาน 36 ตัวที่ได้รับ", 14);
    UITextField *field = [UITextField new];
    field.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    field.textColor = UIColor.whiteColor;
    field.tintColor = gold;
    field.placeholder = @"กรอกรหัส";
    field.autocapitalizationType = UITextAutocapitalizationTypeNone;
    field.autocorrectionType = UITextAutocorrectionTypeNo;
    field.borderStyle = UITextBorderStyleRoundedRect;
    field.backgroundColor = [UIColor colorWithRed:0.14 green:0.09 blue:0.13 alpha:1];
    field.leftView = [[UIView alloc] initWithFrame:CGRectMake(0,0,10,1)];
    field.leftViewMode = UITextFieldViewModeAlways;
    [stack addArrangedSubview:field];
    __weak UITextField *weakField = field;
    UIButton *paste = [UIButton buttonWithType:UIButtonTypeSystem];
    paste.frame = CGRectMake(0,0,60,44);
    [paste setTitle:@"วาง" forState:UIControlStateNormal];
    paste.tintColor = gold;
    [paste addAction:[UIAction actionWithHandler:^(UIAction *a) {
        NSString *s = UIPasteboard.generalPasteboard.string;
        if (s.length) weakField.text = s;
    }] forControlEvents:UIControlEventTouchUpInside];
    field.rightView = paste;
    field.rightViewMode = UITextFieldViewModeAlways;
    UIButton *submit = [UIButton buttonWithType:UIButtonTypeSystem];
    submit.backgroundColor = gold;
    submit.layer.cornerRadius = 24;
    submit.titleLabel.font = [UIFont boldSystemFontOfSize:20];
    [submit setTitle:@"เปิดใช้งาน" forState:UIControlStateNormal];
    [submit setTitleColor:[UIColor colorWithRed:0.02 green:0.08 blue:0.12 alpha:1] forState:UIControlStateNormal];
    [stack addArrangedSubview:submit];
    label(status, 13).textColor = [UIColor colorWithWhite:0.87 alpha:1];
    UIButton *copyButton = [UIButton buttonWithType:UIButtonTypeSystem];
    [copyButton setTitle:@"คัดลอกรหัสเครื่อง (ระบบเดิม)" forState:UIControlStateNormal];
    copyButton.tintColor = gold;
    [stack addArrangedSubview:copyButton];
    UILayoutGuide *safe = v.safeAreaLayoutGuide;
    NSLayoutConstraint *center = [stack.centerYAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.centerYAnchor];
    center.priority = 1000;
    NSLayoutConstraint *bottom = [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor];
    bottom.priority = 999;
    if (@available(iOS 15.0, *)) {
        [scroll.bottomAnchor constraintLessThanOrEqualToAnchor:v.keyboardLayoutGuide.topAnchor].active = YES;
    }
    [NSLayoutConstraint activateConstraints:@[
        [art.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [art.trailingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:-8],
        [art.topAnchor constraintEqualToAnchor:v.topAnchor],
        [art.bottomAnchor constraintEqualToAnchor:v.bottomAnchor],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:8],
        [scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-12],
        [scroll.topAnchor constraintEqualToAnchor:safe.topAnchor], bottom,
        [stack.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor],
        [stack.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor],
        [stack.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor],
        [stack.topAnchor constraintGreaterThanOrEqualToAnchor:scroll.contentLayoutGuide.topAnchor constant:6],
        [scroll.contentLayoutGuide.heightAnchor constraintGreaterThanOrEqualToAnchor:scroll.frameLayoutGuide.heightAnchor], center,
        [field.heightAnchor constraintEqualToConstant:46],
        [submit.heightAnchor constraintEqualToConstant:48],
        [copyButton.heightAnchor constraintEqualToConstant:44]
    ]];
    __weak UIViewController *weakAlert = alert;
    void (^again)(NSString *) = ^(NSString *note) {
        NRAfterAlert(weakAlert, ^{ NRPrompt(vc, device, note, allow); });
    };
    [copyButton addAction:[UIAction actionWithHandler:^(UIAction *action) {
        if (!weakAlert || weakAlert.isBeingDismissed) return;
        [weakField resignFirstResponder];
        UIPasteboard.generalPasteboard.string = device;
        again(@"คัดลอกแล้ว ส่งรหัสเครื่องให้คุณเอเพื่อขอรหัสเปิดใช้งาน");
    }] forControlEvents:UIControlEventTouchUpInside];
    [submit addAction:[UIAction actionWithHandler:^(UIAction *action) {
        if (!weakAlert || weakAlert.isBeingDismissed) return;
        [weakField resignFirstResponder];
        NSString *input = [weakField.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        NSString *code = input.lowercaseString;
        if (code.length == 36 && [code rangeOfCharacterFromSet:[[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"] invertedSet]].location == NSNotFound) {
            NRAfterAlert(weakAlert, ^{
                NROnline(code, ^(BOOL approved, NSString *note) {
                    if (approved) allow(); else NRPrompt(vc, device, note, allow);
                });
            });
            return;
        }
        NSData *sig = [[NSData alloc] initWithBase64EncodedString:input options:0];
        if (!NRValid(device, sig)) { again(@"รหัสไม่ตรงกับเครื่องนี้ กรุณาลองอีกครั้ง"); return; }
        if (!NRSave(@"signature", sig)) { again(@"บันทึกสิทธิ์ไม่สำเร็จ กรุณาลองอีกครั้ง"); return; }
        NRAfterAlert(weakAlert, allow);
    }] forControlEvents:UIControlEventTouchUpInside];
    [vc presentViewController:alert animated:NO completion:nil];
}

static void NRActivate(UIViewController *vc, void (^allow)(void)) {
    NSData *stored = NRRead(@"device");
    NSString *device = stored ? [[NSString alloc] initWithData:stored encoding:NSUTF8StringEncoding] : nil;
    if (!device.length) {
        device = NSUUID.UUID.UUIDString.uppercaseString;
        if (!NRSave(@"device", [device dataUsingEncoding:NSUTF8StringEncoding])) {
            UIAlertController *error = [UIAlertController alertControllerWithTitle:@"การเปิดใช้งาน" message:@"อ่านหรือบันทึกรหัสเครื่องไม่ได้ ปลดล็อกเครื่องแล้วเปิดแอปใหม่" preferredStyle:UIAlertControllerStyleAlert];
            [vc presentViewController:error animated:NO completion:nil];
            return;
        }
    }
    if (NRValid(device, NRRead(@"signature"))) { allow(); return; }
    if (!NRRead(@"online-installation")) {
        NRPrompt(vc, device, @"ต่ออินเทอร์เน็ตครั้งแรก แล้ววางรหัสเปิดใช้งานที่ได้รับ", allow);
        return;
    }
    NROnline(nil, ^(BOOL approved, NSString *note) {
        if (approved) allow(); else NRPrompt(vc, device, note, allow);
    });
}
