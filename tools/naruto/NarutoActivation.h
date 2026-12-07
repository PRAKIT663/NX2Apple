#import <Security/Security.h>
#import "NarutoIssuer.h"

static NSDictionary *NRItem(NSString *account) {
    return @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService:@"Naruto-Storm4-A16/offline/v1",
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

static void NRAfterAlert(UIAlertController *alert, void (^done)(void)) {
    dispatch_async(dispatch_get_main_queue(), ^{
        id<UIViewControllerTransitionCoordinator> tc = alert.transitionCoordinator;
        if (tc && [tc animateAlongsideTransition:nil completion:^(id<UIViewControllerTransitionCoordinatorContext> ctx) { done(); }]) return;
        if (alert.presentingViewController) [alert dismissViewControllerAnimated:NO completion:done];
        else done();
    });
}

static void NRPrompt(UIViewController *vc, NSString *device, NSString *status, void (^allow)(void)) {
    NSString *message = [NSString stringWithFormat:@"%@\n\nรหัสเครื่อง\n%@", status, device];
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"เปิดใช้งาน Naruto" message:message preferredStyle:UIAlertControllerStyleAlert];
    [alert addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.placeholder = @"วางรหัสเปิดใช้งาน";
        field.autocapitalizationType = UITextAutocapitalizationTypeNone;
        field.autocorrectionType = UITextAutocorrectionTypeNo;
    }];
    __weak UIAlertController *weakAlert = alert;
    void (^again)(NSString *) = ^(NSString *note) {
        NRAfterAlert(weakAlert, ^{ NRPrompt(vc, device, note, allow); });
    };
    [alert addAction:[UIAlertAction actionWithTitle:@"คัดลอกรหัสเครื่อง" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        UIPasteboard.generalPasteboard.string = device;
        again(@"คัดลอกแล้ว ส่งรหัสเครื่องให้คุณเอเพื่อขอรหัสเปิดใช้งาน");
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:@"เปิดใช้" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        NSString *input = [weakAlert.textFields.firstObject.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        NSData *sig = [[NSData alloc] initWithBase64EncodedString:input options:0];
        if (!NRValid(device, sig)) { again(@"รหัสไม่ตรงกับเครื่องนี้ กรุณาลองอีกครั้ง"); return; }
        if (!NRSave(@"signature", sig)) { again(@"บันทึกสิทธิ์ไม่สำเร็จ กรุณาลองอีกครั้ง"); return; }
        NRAfterAlert(weakAlert, allow);
    }]];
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
    NRPrompt(vc, device, @"ขอรหัสเฉพาะเครื่องจากคุณเอ แล้ววางเพื่อเปิดใช้แบบออฟไลน์", allow);
}
