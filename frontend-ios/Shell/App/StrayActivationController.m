#import "StrayActivationController.h"
#import "StrayAccessPolicy.h"
@import Security;
#include <stdlib.h>

@interface StrayActivationController () <NSURLSessionTaskDelegate>
@end

@implementation StrayActivationController {
    UITextField *_code;
    UILabel *_status;
    UIButton *_submit;
    NSString *_installation;
    BOOL _checking;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"Stray";
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    self.view.tintColor = [UIColor colorWithRed:0.95 green:0.51 blue:0.20 alpha:1.0];

    _status = [UILabel new];
    _status.numberOfLines = 0;
    _status.textAlignment = NSTextAlignmentCenter;

    _code = [UITextField new];
    _code.placeholder = @"Activation code";
    _code.borderStyle = UITextBorderStyleRoundedRect;
    _code.autocapitalizationType = UITextAutocapitalizationTypeNone;
    _code.autocorrectionType = UITextAutocorrectionTypeNo;
    _code.spellCheckingType = UITextSpellCheckingTypeNo;
    _code.secureTextEntry = YES;
    _code.returnKeyType = UIReturnKeyGo;
    [_code addTarget:self action:@selector(submit) forControlEvents:UIControlEventEditingDidEndOnExit];
    _code.hidden = YES;

    _submit = [UIButton buttonWithType:UIButtonTypeSystem];
    [_submit addTarget:self action:@selector(submit) forControlEvents:UIControlEventTouchUpInside];
    [_submit setTitle:@"Retry" forState:UIControlStateNormal];
    _submit.enabled = NO;

    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[_status, _code, _submit]];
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
    [self submit];
}

- (NSString *)loadInstallation {
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *support = [files URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *directory = [support URLByAppendingPathComponent:@"Activation" isDirectory:YES];
    if (!directory ||
        ![files createDirectoryAtURL:directory withIntermediateDirectories:YES attributes:nil error:NULL] ||
        ![directory setResourceValue:@YES forKey:NSURLIsExcludedFromBackupKey error:NULL]) return nil;

    NSURL *file = [directory URLByAppendingPathComponent:@"installation"];
    NSError *error = nil;
    NSData *data = [NSData dataWithContentsOfURL:file options:0 error:&error];
    if (!data && [error.domain isEqualToString:NSCocoaErrorDomain] && error.code == NSFileReadNoSuchFileError) {
        uint8_t bytes[32];
        arc4random_buf(bytes, sizeof(bytes));
        data = [NSData dataWithBytes:bytes length:sizeof(bytes)];
        if (![data writeToURL:file options:NSDataWritingAtomic error:NULL]) return nil;
    }
    if (data.length != 32) return nil;

    NSMutableString *token = [NSMutableString stringWithCapacity:64];
    const uint8_t *bytes = data.bytes;
    for (NSUInteger i = 0; i < data.length; i++) [token appendFormat:@"%02x", (unsigned int)bytes[i]];
    return token;
}

// The installation file is excluded from backups. A Keychain receipt belongs to that
// installation and this device; the server's redeemable code is never persisted.
- (NSDictionary *)receiptQuery {
    return @{(__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService: @"com.nx2apple.stray.activation",
             (__bridge id)kSecAttrAccount: _installation};
}

- (BOOL)hasOfflineAccess {
    NSMutableDictionary *query = [[self receiptQuery] mutableCopy];
    query[(__bridge id)kSecReturnData] = @YES;
    CFTypeRef item = NULL;
    OSStatus status = SecItemCopyMatching((__bridge CFDictionaryRef)query, &item);
    NSData *stored = CFBridgingRelease(item);
    return status == errSecSuccess && [stored isEqualToData:[@"stray:1" dataUsingEncoding:NSUTF8StringEncoding]];
}

- (BOOL)rememberAccess {
    if ([self hasOfflineAccess]) return YES;
    NSMutableDictionary *query = [[self receiptQuery] mutableCopy];
    query[(__bridge id)kSecAttrAccessible] = (__bridge id)kSecAttrAccessibleWhenUnlockedThisDeviceOnly;
    query[(__bridge id)kSecValueData] = [@"stray:1" dataUsingEncoding:NSUTF8StringEncoding];
    return SecItemAdd((__bridge CFDictionaryRef)query, NULL) == errSecSuccess;
}

- (void)forgetAccess {
    OSStatus status = SecItemDelete((__bridge CFDictionaryRef)[self receiptQuery]);
    if (status != errSecSuccess && status != errSecItemNotFound) {
        // Invalidate the installation binding too if the device could not delete its receipt.
        NSURL *support = [NSFileManager.defaultManager URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
        [NSFileManager.defaultManager removeItemAtURL:[support URLByAppendingPathComponent:@"Activation/installation"] error:NULL];
        _installation = nil;
    }
}

// The installation token and activation code are scoped to the configured Worker.
- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task
        willPerformHTTPRedirection:(NSHTTPURLResponse *)response newRequest:(NSURLRequest *)request
        completionHandler:(void (^)(NSURLRequest *))completionHandler {
    completionHandler(nil);
}

- (void)submit {
    if (_checking) return;
    [self.view endEditing:YES];
    NSString *code = _code.hidden ? nil : [[_code.text stringByTrimmingCharactersInSet:
        NSCharacterSet.whitespaceAndNewlineCharacterSet] lowercaseString];
    if (code && (code.length != 36 || [code rangeOfCharacterFromSet:
        [[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"] invertedSet]].location != NSNotFound)) {
        _status.text = @"Enter the 36-character activation code.";
        return;
    }
    _installation = _installation ?: [self loadInstallation];
    if (!_installation) {
        _status.text = @"Could not load this installation’s activation data. Try again.";
        _submit.enabled = YES;
        return;
    }

    _checking = YES;
    _status.text = @"Checking access for Stray…";
    _submit.enabled = NO;
    _code.enabled = NO;
    NSURL *base = [NSURL URLWithString:@"https://dragon-ball-activation.fcprakit02443.workers.dev"];
    NSURL *url = [base URLByAppendingPathComponent:code ? @"redeem" : @"check"];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url];
    request.timeoutInterval = 10;
    request.cachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
    request.HTTPMethod = @"POST";
    [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    NSMutableDictionary *body = [@{
        @"game": @"stray",
        @"installationToken": _installation,
    } mutableCopy];
    if (code) body[@"activationCode"] = code;
    request.HTTPBody = [NSJSONSerialization dataWithJSONObject:body options:0 error:NULL];

    NSURLSession *session = [NSURLSession sessionWithConfiguration:NSURLSessionConfiguration.ephemeralSessionConfiguration
                                                          delegate:self delegateQueue:nil];
    [[session dataTaskWithRequest:request completionHandler:
        ^(NSData *data, NSURLResponse *response, NSError *error) {
        [session finishTasksAndInvalidate];
        NSInteger status = [response isKindOfClass:NSHTTPURLResponse.class] ?
            ((NSHTTPURLResponse *)response).statusCode : 0;
        id payload = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
        id allowed = [payload isKindOfClass:NSDictionary.class] ? payload[@"allowed"] : nil;
        dispatch_async(dispatch_get_main_queue(), ^{
            self->_checking = NO;
            BOOL offline = [error.domain isEqualToString:NSURLErrorDomain] &&
                error.code == NSURLErrorNotConnectedToInternet;
            BOOL boolean = allowed && CFGetTypeID((__bridge CFTypeRef)allowed) == CFBooleanGetTypeID();
            StrayAccess result = stray_access_result(code != nil, status, error != nil,
                offline, boolean ? ([allowed boolValue] ? 1 : 0) : -1);
            if (result == StrayAccessGranted) {
                if (![self rememberAccess]) {
                    self->_status.text = @"Could not save activation on this iPhone. Unlock the device and retry.";
                } else {
                    if (self.onAllowed) self.onAllowed();
                    return;
                }
            } else if (result == StrayAccessCheckLocal && [self hasOfflineAccess]) {
                if (self.onAllowed) self.onAllowed();
                return;
            } else if (result == StrayAccessDenied) {
                [self forgetAccess];
                self->_code.hidden = NO;
                [self->_submit setTitle:@"Activate" forState:UIControlStateNormal];
                self->_status.text = code ? @"This code could not activate Stray on this iPhone." :
                    @"Enter your Stray activation code.";
            } else {
                self->_status.text = offline ? @"Connect to the internet to activate Stray on this iPhone first." :
                    @"Could not verify access. Check your connection and retry.";
            }
            self->_code.enabled = YES;
            self->_submit.enabled = YES;
        });
    }] resume];
}
@end
