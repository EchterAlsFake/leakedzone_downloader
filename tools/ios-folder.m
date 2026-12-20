// Access to a Files folder is scoped to the URL returned by the document picker.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#import <UIKit/UIKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

static NSString *const key = @"downloadFolder";
static NSURL *current;
static NSString *result;
static BOOL pending;

static void selectURL(NSURL *url) {
    if (![url startAccessingSecurityScopedResource]) {
        result = @"!";
        return;
    }
    NSData *bookmark = [url bookmarkDataWithOptions:NSURLBookmarkCreationMinimalBookmark
                    includingResourceValuesForKeys:nil relativeToURL:nil error:nil];
    if (!bookmark) {
        [url stopAccessingSecurityScopedResource];
        result = @"!";
        return;
    }
    [current stopAccessingSecurityScopedResource];
    current = url;
    [NSUserDefaults.standardUserDefaults setObject:bookmark forKey:key];
    result = url.path;
}

@interface FolderDelegate : NSObject<UIDocumentPickerDelegate, UIAdaptivePresentationControllerDelegate>
@end
@implementation FolderDelegate
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    selectURL(urls.firstObject);
    pending = NO;
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)controller {
    pending = NO;
}
- (void)presentationControllerDidDismiss:(UIPresentationController *)controller {
    pending = NO;
}
@end

// Called by the Qt GUI thread, which is the main thread on iOS.
static PyObject *pick(PyObject *self, PyObject *args) {
    static FolderDelegate *delegate;
    if (pending) Py_RETURN_NONE;
    delegate = [FolderDelegate new];
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc]
            initForOpeningContentTypes:@[UTTypeFolder] asCopy:NO];
    picker.delegate = delegate;
    picker.directoryURL = current;
    picker.presentationController.delegate = delegate;
    result = @"!";
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if (scene.activationState != UISceneActivationStateForegroundActive ||
                ![scene isKindOfClass:UIWindowScene.class]) continue;
        for (UIWindow *window in ((UIWindowScene *)scene).windows) {
            if (!window.isKeyWindow || !window.rootViewController) continue;
            UIViewController *host = window.rootViewController;
            while (host.presentedViewController) host = host.presentedViewController;
            result = @"";
            pending = YES;
            [host presentViewController:picker animated:YES completion:nil];
            Py_RETURN_NONE;
        }
    }
    Py_RETURN_NONE;
}

static PyObject *pollResult(PyObject *self, PyObject *args) {
    if (pending) Py_RETURN_NONE;
    return PyUnicode_FromString(result.UTF8String ?: "");
}

static PyObject *restore(PyObject *self, PyObject *args) {
    NSData *data = [NSUserDefaults.standardUserDefaults dataForKey:key];
    result = @"";
    if (data) {
        BOOL stale = NO;
        NSURL *url = [NSURL URLByResolvingBookmarkData:data options:0 relativeToURL:nil
                                   bookmarkDataIsStale:&stale error:nil];
        selectURL(url);
    }
    return pollResult(self, args);
}

static PyObject *reset(PyObject *self, PyObject *args) {
    [current stopAccessingSecurityScopedResource];
    current = nil;
    [NSUserDefaults.standardUserDefaults removeObjectForKey:key];
    Py_RETURN_NONE;
}

static PyMethodDef methods[] = {
    {"pick", pick, METH_NOARGS, NULL}, {"poll", pollResult, METH_NOARGS, NULL},
    {"restore", restore, METH_NOARGS, NULL}, {"reset", reset, METH_NOARGS, NULL}, {NULL}
};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "_ios_folder", NULL, -1, methods};
PyMODINIT_FUNC PyInit__ios_folder(void) { return PyModule_Create(&module); }
