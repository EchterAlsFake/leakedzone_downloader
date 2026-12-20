package me.echteralsfake.leakedzone;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Log;
import org.kivy.android.PythonActivity;

/** Keep the existing Qt process and its single Python queue running off screen. */
public final class DownloadService extends Service {
    private static final String CHANNEL = "downloads";
    private static volatile boolean requested;
    private static boolean asked;
    private PowerManager.WakeLock wakeLock;

    public static boolean install(int version) { return UpdateProvider.install(version); }

    // Called via JNI on Qt's application thread. A negative command only checks status.
    public static boolean update(int command) {
        if (command < 0) return requested;
        PythonActivity activity = PythonActivity.mActivity;
        if (activity == null) return false;
        Intent intent = new Intent(activity, DownloadService.class);
        requested = command != 0;
        if (requested) {
            try {
                activity.startForegroundService(intent);
            } catch (IllegalStateException | SecurityException e) {
                Log.w("DownloadService", "Background downloads unavailable", e);
                requested = false;
                return false;
            }
            if (Build.VERSION.SDK_INT >= 33 && !asked
                    && activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                        != PackageManager.PERMISSION_GRANTED) {
                asked = true;
                activity.runOnUiThread(() -> activity.requestPermissions(
                        new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1001));
            }
        } else {
            activity.stopService(intent);
        }
        return true;
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(
                CHANNEL, "Downloads", NotificationManager.IMPORTANCE_LOW));
        Intent open = new Intent(this, PythonActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent queue = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder notification = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Downloading files")
                .setContentText("Tap to view your queue")
                .setContentIntent(queue)
                .setOngoing(true)
                .setOnlyAlertOnce(true);
        if (Build.VERSION.SDK_INT >= 31) {
            notification.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        }
        try {
            startForeground(1, notification.build());
            if (!requested) {
                stopSelf(startId);
            } else if (wakeLock == null) {
                wakeLock = getSystemService(PowerManager.class).newWakeLock(
                        PowerManager.PARTIAL_WAKE_LOCK, "LeakedZone:Downloads");
                wakeLock.acquire();
            }
        } catch (IllegalStateException | SecurityException e) {
            Log.w("DownloadService", "Cannot keep downloads running", e);
            requested = false;
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    @Override public void onTimeout(int startId, int type) {
        requested = false;
        stopSelf();
    }

    @Override public void onDestroy() {
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
