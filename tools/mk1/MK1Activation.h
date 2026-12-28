// Included by the engine's main.m. The gate of the Dragon Ball build (tools/activation/DragonBallActivation.h, branch experiment/dragon-ball-iphone) for Mortal Kombat 1:
// the same Cloudflare service (/redeem, /check), the same 36-character codes, one device to a code, and play without a connection after a first approval.
// The installation's token is in the Keychain (as DBIdentity does it there), so the same device keeps its code after the app is removed and installed again,
// as long as the app is signed for the same team and bundle ID. The items never leave the device.
#include <stdlib.h>
#import <Security/Security.h>

#define MK1_GAME @"mortal-kombat-1"
#define MK1_SERVICE @"MortalKombat1/activation/v1"

static NSDictionary *mk1_item(NSString *account) {
    return @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService:MK1_SERVICE,
             (__bridge id)kSecAttrAccount:account};
}
static OSStatus mk1_read(NSString *account, NSData **out) {
    NSMutableDictionary *q = [mk1_item(account) mutableCopy];
    q[(__bridge id)kSecReturnData] = @YES;
    CFTypeRef raw = NULL;
    OSStatus s = SecItemCopyMatching((__bridge CFDictionaryRef)q, &raw);
    *out = s == errSecSuccess ? CFBridgingRelease(raw) : nil;
    return s;
}
static BOOL mk1_save(NSString *account, NSData *data) {
    NSDictionary *item = mk1_item(account);
    NSDictionary *attrs = @{(__bridge id)kSecValueData:data,
                            (__bridge id)kSecAttrAccessible:(__bridge id)kSecAttrAccessibleWhenUnlockedThisDeviceOnly};
    NSMutableDictionary *q = [item mutableCopy];
    [q addEntriesFromDictionary:attrs];
    OSStatus s = SecItemAdd((__bridge CFDictionaryRef)q, NULL);
    if (s == errSecDuplicateItem) s = SecItemUpdate((__bridge CFDictionaryRef)item, (__bridge CFDictionaryRef)attrs);
    return s == errSecSuccess;
}

@interface MK1Activation : UIViewController
@property (nonatomic, copy) void (^onAllowed)(void);
@end

@implementation MK1Activation {
    UITextField *_code;
    UILabel *_status;
    UIButton *_submit;
    NSString *_installation;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    self.view.backgroundColor = UIColor.blackColor;

    UILabel *title = [UILabel new];
    title.text = @"เปิดใช้งาน Mortal Kombat 1";
    title.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    title.textAlignment = NSTextAlignmentCenter;

    _status = [UILabel new];
    _status.numberOfLines = 0;
    _status.textAlignment = NSTextAlignmentCenter;
    _status.textColor = UIColor.secondaryLabelColor;

    _code = [UITextField new];
    _code.placeholder = @"รหัส 36 ตัว";
    _code.borderStyle = UITextBorderStyleRoundedRect;
    _code.autocapitalizationType = UITextAutocapitalizationTypeNone;
    _code.autocorrectionType = UITextAutocorrectionTypeNo;
    _code.spellCheckingType = UITextSpellCheckingTypeNo;
    _code.clearButtonMode = UITextFieldViewModeWhileEditing;
    _code.returnKeyType = UIReturnKeyGo;
    [_code addTarget:self action:@selector(submit) forControlEvents:UIControlEventEditingDidEndOnExit];
    _code.hidden = YES;

    _submit = [UIButton buttonWithType:UIButtonTypeSystem];
    [_submit addTarget:self action:@selector(submit) forControlEvents:UIControlEventTouchUpInside];
    [_submit setTitle:@"ลองอีกครั้ง" forState:UIControlStateNormal];
    _submit.titleLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    _submit.enabled = NO;

    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, _status, _code, _submit]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 12;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];

    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    NSLayoutConstraint *width = [stack.widthAnchor constraintEqualToConstant:400];
    width.priority = UILayoutPriorityDefaultHigh;
    NSLayoutConstraint *middle = [stack.centerYAnchor constraintEqualToAnchor:safe.centerYAnchor];
    middle.priority = UILayoutPriorityDefaultHigh;   // gives way to the keyboard, which covers half a phone held sideways
    [NSLayoutConstraint activateConstraints:@[
        width, middle,
        [stack.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],
        [stack.leadingAnchor constraintGreaterThanOrEqualToAnchor:safe.leadingAnchor constant:20],
        [stack.trailingAnchor constraintLessThanOrEqualToAnchor:safe.trailingAnchor constant:-20],
        [stack.bottomAnchor constraintLessThanOrEqualToAnchor:self.view.keyboardLayoutGuide.topAnchor constant:-8],
    ]];
    [self submit];
}

- (NSString *)loadInstallation {
    NSData *data = nil;
    OSStatus found = mk1_read(@"installation", &data);
    if (found == errSecItemNotFound) {   // only then: with a locked Keychain a new token would lose the code this device has
        uint8_t bytes[32];
        if (SecRandomCopyBytes(kSecRandomDefault, sizeof(bytes), bytes) != errSecSuccess) return nil;
        data = [NSData dataWithBytes:bytes length:sizeof(bytes)];
        if (!mk1_save(@"installation", data)) return nil;
    }
    if (data.length != 32) return nil;
    NSMutableString *token = [NSMutableString stringWithCapacity:64];
    const uint8_t *bytes = data.bytes;
    for (NSUInteger i = 0; i < data.length; i++) [token appendFormat:@"%02x", (unsigned int)bytes[i]];
    return token;
}

- (BOOL)hasReceipt {
    NSData *data = nil;
    return mk1_read(@"redeemed", &data) == errSecSuccess && [data isEqual:[_installation dataUsingEncoding:NSUTF8StringEncoding]];
}

- (void)submit {
    [self.view endEditing:YES];
    NSString *code = _code.hidden ? nil : [[_code.text stringByTrimmingCharactersInSet:
        NSCharacterSet.whitespaceAndNewlineCharacterSet] lowercaseString];
    if (code && (code.length != 36 || [code rangeOfCharacterFromSet:
        [[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"] invertedSet]].location != NSNotFound)) {
        _status.text = @"รหัสต้องมี 36 ตัว ใช้เฉพาะ 0-9 และ a-f";
        return;
    }
    _installation = _installation ?: [self loadInstallation];
    if (!_installation) {
        _status.text = @"อ่านข้อมูลเครื่องไม่ได้ ปลดล็อกเครื่องแล้วลองอีกครั้ง";
        _submit.enabled = YES;
        return;
    }

    _status.text = @"กำลังตรวจสิทธิ์…";
    _submit.enabled = NO;
    _code.enabled = NO;
    NSURL *base = [NSURL URLWithString:@"https://dragon-ball-activation.fcprakit02443.workers.dev"];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:[base URLByAppendingPathComponent:code ? @"redeem" : @"check"]];
    request.timeoutInterval = 10;
    request.HTTPMethod = @"POST";
    [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    NSMutableDictionary *body = [@{@"game": MK1_GAME, @"installationToken": _installation} mutableCopy];
    if (code) body[@"activationCode"] = code;
    request.HTTPBody = [NSJSONSerialization dataWithJSONObject:body options:0 error:NULL];

    [[[NSURLSession sharedSession] dataTaskWithRequest:request completionHandler:
        ^(NSData *data, NSURLResponse *response, NSError *error) {
        NSInteger status = [response isKindOfClass:NSHTTPURLResponse.class] ? ((NSHTTPURLResponse *)response).statusCode : 0;
        id payload = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
        id allowed = [payload isKindOfClass:NSDictionary.class] ? payload[@"allowed"] : nil;
        dispatch_async(dispatch_get_main_queue(), ^{ [self answer:allowed status:status error:error code:code]; });
    }] resume];
}

- (void)answer:(id)allowed status:(NSInteger)status error:(NSError *)error code:(NSString *)code {
    if (!error && status == 200 && [allowed isEqual:@YES]) {
        if (mk1_save(@"redeemed", [_installation dataUsingEncoding:NSUTF8StringEncoding])) {
            if (self.onAllowed) self.onAllowed();
            return;
        }
        _status.text = @"บันทึกสิทธิ์ไม่ได้ ปลดล็อกเครื่องแล้วลองอีกครั้ง";
    } else if (!code && [error.domain isEqualToString:NSURLErrorDomain] &&
               (error.code == NSURLErrorNotConnectedToInternet || error.code == NSURLErrorNetworkConnectionLost ||
                error.code == NSURLErrorTimedOut) && [self hasReceipt]) {
        if (self.onAllowed) self.onAllowed();   // no connection, and this device was approved before
        return;
    } else if (!error && status == (code ? 403 : 200) && [allowed isEqual:@NO]) {
        if (!code) SecItemDelete((__bridge CFDictionaryRef)mk1_item(@"redeemed"));   // revoked, or never activated
        _code.hidden = NO;
        [_submit setTitle:@"เปิดใช้งาน" forState:UIControlStateNormal];
        _status.text = code ? @"รหัสนี้ใช้กับเครื่องนี้ไม่ได้ อาจหมดอายุหรือถูกใช้กับเครื่องอื่นแล้ว" : @"วางรหัส 36 ตัวเพื่อเริ่มเล่น ใช้อินเทอร์เน็ตเฉพาะครั้งแรก";
    } else {
        _status.text = @"ตรวจสิทธิ์ไม่ได้ ตรวจอินเทอร์เน็ตแล้วลองอีกครั้ง";
    }
    _code.enabled = YES;
    _submit.enabled = YES;
}
@end
