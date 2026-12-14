// Included by the pinned iOS engine's main.m for the Saints Row IV IPA.
#include <stdlib.h>
#import <Security/Security.h>

@interface SR4Activation : UIViewController <NSURLSessionTaskDelegate>
@property (nonatomic, copy) void (^onAllowed)(void);
@end

@implementation SR4Activation {
    UITextField *_code;
    UILabel *_status;
    UIButton *_submit;
    NSString *_installation;
    BOOL _busy;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = [UIColor colorWithRed:.075 green:.036 blue:.12 alpha:1];

    UILabel *title = [UILabel new];
    title.text = @"Saints Row IV";
    title.font = [UIFont boldSystemFontOfSize:24];
    self.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    title.textColor = [UIColor colorWithRed:1 green:.81 blue:.44 alpha:1];
    self.view.tintColor = title.textColor;
    title.textAlignment = NSTextAlignmentCenter;
    _status = [UILabel new];
    _status.numberOfLines = 0;
    _status.textAlignment = NSTextAlignmentCenter;

    _code = [UITextField new];
    _code.placeholder = @"วางรหัสเปิดใช้งาน 36 ตัว";
    _code.borderStyle = UITextBorderStyleRoundedRect;
    _code.autocapitalizationType = UITextAutocapitalizationTypeNone;
    _code.autocorrectionType = UITextAutocorrectionTypeNo;
    _code.spellCheckingType = UITextSpellCheckingTypeNo;
    _code.secureTextEntry = YES;
    _code.returnKeyType = UIReturnKeyGo;
    [_code addTarget:self action:@selector(submit) forControlEvents:UIControlEventEditingDidEndOnExit];
    BOOL activatedHere = [[NSUserDefaults standardUserDefaults] boolForKey:@"SR4ExplicitRedeemV1"];
    if (activatedHere) _installation = [self loadInstallation];
    _code.hidden = activatedHere && _installation != nil && [self hasOfflineReceipt];

    _submit = [UIButton buttonWithType:UIButtonTypeSystem];
    [_submit addTarget:self action:@selector(submit) forControlEvents:UIControlEventTouchUpInside];
    [_submit setTitle:(_code.hidden ? @"ลองอีกครั้ง" : @"เปิดใช้งาน") forState:UIControlStateNormal];
    _submit.enabled = !_code.hidden;

    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, _status, _code, _submit]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 12;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];

    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    NSLayoutConstraint *preferredWidth = [stack.widthAnchor constraintEqualToConstant:360];
    preferredWidth.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        preferredWidth,
        [stack.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],
        [stack.centerYAnchor constraintEqualToAnchor:safe.centerYAnchor],
        [stack.leadingAnchor constraintGreaterThanOrEqualToAnchor:safe.leadingAnchor constant:20],
        [stack.trailingAnchor constraintLessThanOrEqualToAnchor:safe.trailingAnchor constant:-20],
    ]];
    // Defer even cached approvals until the window owns this controller.
    if (_code.hidden) {
        dispatch_async(dispatch_get_main_queue(), ^{ [self submit]; });
    } else {
        _status.text = @"กรอกรหัสเปิดใช้งาน Saints Row IV สำหรับเครื่องนี้";
    }
}

- (NSString *)loadInstallation {
    NSDictionary *lookup = @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService:@"SaintsRowIV/redeemed/v1",
        (__bridge id)kSecAttrAccount:@"installation-token",
        (__bridge id)kSecReturnData:@YES};
    CFTypeRef result = NULL;
    OSStatus status = SecItemCopyMatching((__bridge CFDictionaryRef)lookup, &result);
    NSData *data = nil;
    if (status == errSecItemNotFound) {
        uint8_t raw[32];
        if (SecRandomCopyBytes(kSecRandomDefault, sizeof(raw), raw) != errSecSuccess) return nil;
        data = [NSData dataWithBytes:raw length:sizeof(raw)];
        NSMutableDictionary *item = lookup.mutableCopy;
        [item removeObjectForKey:(__bridge id)kSecReturnData];
        item[(__bridge id)kSecAttrAccessible] = (__bridge id)kSecAttrAccessibleWhenUnlockedThisDeviceOnly;
        item[(__bridge id)kSecValueData] = data;
        if (SecItemAdd((__bridge CFDictionaryRef)item, NULL) != errSecSuccess) return nil;
    } else if (status == errSecSuccess) {
        data = CFBridgingRelease(result);
    } else return nil;
    if (data.length != 32) return nil;

    NSMutableString *token = [NSMutableString stringWithCapacity:64];
    const uint8_t *bytes = data.bytes;
    for (NSUInteger i = 0; i < data.length; i++) [token appendFormat:@"%02x", (unsigned int)bytes[i]];
    return token;
}

- (NSDictionary *)receiptItem {
    return @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService:@"SaintsRowIV/redeemed/v1",
             (__bridge id)kSecAttrAccount:@"installation"};
}

- (BOOL)hasOfflineReceipt {
    NSMutableDictionary *q = [[self receiptItem] mutableCopy];
    q[(__bridge id)kSecReturnData] = @YES;
    CFTypeRef raw = NULL;
    if (SecItemCopyMatching((__bridge CFDictionaryRef)q, &raw) != errSecSuccess) return NO;
    NSData *data = CFBridgingRelease(raw);
    return [data isEqual:[_installation dataUsingEncoding:NSUTF8StringEncoding]];
}

- (BOOL)rememberApproval {
    NSMutableDictionary *item = [[self receiptItem] mutableCopy];
    NSDictionary *attrs = @{(__bridge id)kSecValueData:[_installation dataUsingEncoding:NSUTF8StringEncoding],
                            (__bridge id)kSecAttrAccessible:(__bridge id)kSecAttrAccessibleWhenUnlockedThisDeviceOnly};
    [item addEntriesFromDictionary:attrs];
    OSStatus status = SecItemAdd((__bridge CFDictionaryRef)item, NULL);
    if (status == errSecDuplicateItem) {
        status = SecItemUpdate((__bridge CFDictionaryRef)[self receiptItem], (__bridge CFDictionaryRef)attrs);
    }
    return status == errSecSuccess;
}

- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task
 willPerformHTTPRedirection:(NSHTTPURLResponse *)response newRequest:(NSURLRequest *)request
 completionHandler:(void (^)(NSURLRequest *))completionHandler {
    completionHandler(nil);
}

- (void)submit {
    if (_busy) return;
    [self.view endEditing:YES];
    NSString *code = _code.hidden ? nil : [[_code.text stringByTrimmingCharactersInSet:
        NSCharacterSet.whitespaceAndNewlineCharacterSet] lowercaseString];
    if (code && (code.length != 36 || [code rangeOfCharacterFromSet:
        [[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"] invertedSet]].location != NSNotFound)) {
        _status.text = @"กรุณากรอกรหัส 36 ตัว ใช้ตัวเลขและ A ถึง F";
        return;
    }
    _installation = _installation ?: [self loadInstallation];
    if (!_installation) {
        _status.text = @"อ่านข้อมูลเครื่องไม่ได้ กรุณาปลดล็อกเครื่องแล้วลองใหม่";
        _submit.enabled = YES;
        return;
    }

    _busy = YES;
    _status.text = @"กำลังตรวจสอบสิทธิ์…";
    _submit.enabled = NO;
    _code.enabled = NO;
    NSURL *base = [NSURL URLWithString:@"https://dragon-ball-activation.fcprakit02443.workers.dev"];
    NSURL *url = [base URLByAppendingPathComponent:code ? @"redeem" : @"check"];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url];
    request.timeoutInterval = 10;
    request.HTTPMethod = @"POST";
    [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    NSMutableDictionary *body = [@{
        @"game": @"saints-row-iv",
        @"installationToken": _installation,
    } mutableCopy];
    if (code) body[@"activationCode"] = code;
    request.HTTPBody = [NSJSONSerialization dataWithJSONObject:body options:0 error:NULL];

    NSURLSessionConfiguration *cfg = NSURLSessionConfiguration.ephemeralSessionConfiguration;
    cfg.timeoutIntervalForResource = 15;
    NSURLSession *session = [NSURLSession sessionWithConfiguration:cfg delegate:self delegateQueue:nil];
    [[session dataTaskWithRequest:request completionHandler:
        ^(NSData *data, NSURLResponse *response, NSError *error) {
        NSInteger status = [response isKindOfClass:NSHTTPURLResponse.class] ?
            ((NSHTTPURLResponse *)response).statusCode : 0;
        id payload = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
        id allowed = [payload isKindOfClass:NSDictionary.class] ? payload[@"allowed"] : nil;
        dispatch_async(dispatch_get_main_queue(), ^{
            self->_busy = NO;
            if (!error && status == 200 && allowed == (__bridge id)kCFBooleanTrue) {
                if ([self rememberApproval]) {
                    if (code) [[NSUserDefaults standardUserDefaults] setBool:YES forKey:@"SR4ExplicitRedeemV1"];
                    if (self.onAllowed) self.onAllowed();
                } else {
                    self->_status.text = @"บันทึกสิทธิ์ไม่ได้ กรุณาปลดล็อกเครื่องแล้วลองอีกครั้ง";
                    self->_submit.enabled = YES;
                    self->_code.enabled = YES;
                }
                return;
            }
            if (!code && [error.domain isEqualToString:NSURLErrorDomain] &&
                (error.code == NSURLErrorNotConnectedToInternet || error.code == NSURLErrorNetworkConnectionLost ||
                 error.code == NSURLErrorTimedOut) && [self hasOfflineReceipt]) {
                if (self.onAllowed) self.onAllowed();
                return;
            }
            if (!error && status == (code ? 403 : 200) && allowed == (__bridge id)kCFBooleanFalse) {
                [[NSUserDefaults standardUserDefaults] removeObjectForKey:@"SR4ExplicitRedeemV1"];
                OSStatus removed = SecItemDelete((__bridge CFDictionaryRef)[self receiptItem]);
                if (removed != errSecSuccess && removed != errSecItemNotFound) {
                    self->_status.text = @"กรุณาปลดล็อกเครื่องแล้วลองอีกครั้ง";
                    self->_submit.enabled = YES;
                    return;
                }
                self->_code.hidden = NO;
                [self->_submit setTitle:@"เปิดใช้งาน" forState:UIControlStateNormal];
                self->_status.text = code ? @"รหัสไม่ถูกต้อง หมดเวลา หรือผูกกับเครื่องอื่นแล้ว" :
                    @"ต่ออินเทอร์เน็ตแล้วใส่รหัสเปิดใช้งาน Saints Row IV สำหรับเครื่องนี้";
            } else {
                self->_status.text = @"ติดต่อระบบไม่ได้ กรุณาตรวจอินเทอร์เน็ตแล้วลองอีกครั้ง";
            }
            self->_code.enabled = YES;
            self->_submit.enabled = YES;
        });
    }] resume];
    [session finishTasksAndInvalidate];
}
@end
