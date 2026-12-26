package org.parliamo.reader;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;

/** Lets the app play and download while the phone is locked, with one notification to show for it. */
public final class Keep extends Service {
    static final int PLAYING = 1, LOADING = 2;
    private static final Notification[] wanted = new Notification[3];
    private static Keep running;

    static Notification.Builder builder(Context context) {
        NotificationChannel channel = new NotificationChannel("reader", "Parliamo", NotificationManager.IMPORTANCE_LOW);
        channel.setShowBadge(false);
        context.getSystemService(NotificationManager.class).createNotificationChannel(channel);
        return new Notification.Builder(context, "reader").setSmallIcon(R.drawable.book).setOngoing(true)
                .setOnlyAlertOnce(true).setVisibility(Notification.VISIBILITY_PUBLIC);
    }

    static void show(Context context, int why, Notification.Builder notification) {
        wanted[why] = notification.build();
        try {
            if (running == null) context.startForegroundService(new Intent(context, Keep.class));
            else running.update();
        } catch (IllegalStateException background) {
            // Android only allows this from the open app. Playback itself continues while it can.
        }
    }

    static void stop(int why) {
        wanted[why] = null;
        if (running != null) running.update();
    }

    private void update() {
        Notification shown = wanted[PLAYING] != null ? wanted[PLAYING] : wanted[LOADING];
        if (shown == null) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return;
        }
        startForeground(1, shown, (wanted[PLAYING] != null ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK : 0)
                | (wanted[LOADING] != null ? ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC : 0));
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        running = this;
        // Android insists on a notification even when there is nothing left to do.
        startForeground(1, wanted[PLAYING] != null ? wanted[PLAYING] : builder(this).build(), wanted[PLAYING] != null
                ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK : ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        update();
        return START_NOT_STICKY;
    }

    @Override public void onTaskRemoved(Intent intent) {
        wanted[PLAYING] = wanted[LOADING] = null;
        update();
    }

    /** Android 15 ends background downloads after six hours a day. They go on when the app is opened again. */
    @Override public void onTimeout(int id, int type) {
        wanted[LOADING] = null;
        update();
    }

    @Override public void onDestroy() { running = null; }
    @Override public IBinder onBind(Intent intent) { return null; }
}
