package org.parliamo.reader;

import android.media.MediaDataSource;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;

/** A recording from a certain byte onwards. It can be played while it is still arriving: the player waits for what is missing. */
final class Sound extends MediaDataSource {
    private static final int PATIENCE = 30_000;

    final int start;                            // milliseconds into the recording
    private final RandomAccessFile in;
    private final long offset, size;
    private boolean closed;

    /** `size` is that of the complete file. */
    Sound(File file, long size, long offset, int start) throws IOException {
        in = new RandomAccessFile(file, "r");
        this.size = size;
        this.offset = offset;
        this.start = start;
    }

    @Override public synchronized int readAt(long position, byte[] buffer, int at, int count) throws IOException {
        long from = offset + position;
        if (count == 0) return 0;
        if (closed || from >= size) return -1;
        // Android looks for a title in the last bytes of an MP3 before it starts. There is no need to wait for that.
        if (from >= size - 1024 && in.length() < size - 65536) return -1;
        for (int waited = 0; in.length() <= from; waited += 100) {
            if (waited >= PATIENCE) throw new IOException("The recording stopped arriving");
            try { wait(100); } catch (InterruptedException e) { return -1; }
            if (closed) return -1;
        }
        in.seek(from);
        return in.read(buffer, at, count);
    }

    @Override public long getSize() { return size - offset; }

    /** Also lets go of a player that is waiting. */
    @Override public synchronized void close() throws IOException {
        closed = true;
        notifyAll();
        in.close();
    }
}
