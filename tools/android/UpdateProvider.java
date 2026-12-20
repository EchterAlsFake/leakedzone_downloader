package me.echteralsfake.leakedzone;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;
import java.util.Arrays;
import org.kivy.android.PythonActivity;

/** Read-only, temporary access to exactly one verified APK for the system installer. */
public final class UpdateProvider extends ContentProvider {
    private static final Uri URI = Uri.parse("content://me.echteralsfake.leakedzone.updates/update.apk");
    private static final String APK = "application/vnd.android.package-archive";

    static boolean install(int version) {
        PythonActivity activity = PythonActivity.mActivity;
        PackageManager pm = activity.getPackageManager();
        File apk = new File(activity.getFilesDir(), "update.apk");
        try {
            PackageInfo next = pm.getPackageArchiveInfo(apk.getPath(), PackageManager.GET_SIGNING_CERTIFICATES);
            PackageInfo app = pm.getPackageInfo(activity.getPackageName(), PackageManager.GET_SIGNING_CERTIFICATES);
            if (next == null || !app.packageName.equals(next.packageName)
                    || next.getLongVersionCode() != version || version <= app.getLongVersionCode()
                    || next.signingInfo == null || !Arrays.equals(app.signingInfo.getApkContentsSigners(),
                                next.signingInfo.getApkContentsSigners())) return false;
            activity.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(URI, APK)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
            return true;
        } catch (PackageManager.NameNotFoundException | RuntimeException error) {
            return false;
        }
    }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return URI.equals(uri) ? APK : null; }
    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!URI.equals(uri) || !"r".equals(mode)) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(new File(getContext().getFilesDir(), "update.apk"),
                ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Cursor query(Uri uri, String[] fields, String selection, String[] args, String order) {
        if (!URI.equals(uri)) return null;
        MatrixCursor result = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        result.addRow(new Object[]{"update.apk", new File(getContext().getFilesDir(), "update.apk").length()});
        return result;
    }
    @Override public int delete(Uri uri, String where, String[] args) { throw new UnsupportedOperationException(); }
    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String where, String[] args) { throw new UnsupportedOperationException(); }
}
