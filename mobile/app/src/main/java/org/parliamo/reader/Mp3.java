package org.parliamo.reader;

import android.media.MediaDataSource;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.util.Arrays;

/**
 * An MP3 opened at an exact moment. Android estimates positions in podcast files from a coarse
 * table, up to 13 seconds off, so the highlighted word would be wrong after a jump. Here the player
 * is given the file from the right frame onwards, and the time of that frame is known exactly.
 */
final class Mp3 extends MediaDataSource {
    private static final int[] RATES1 = {0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320};
    private static final int[] RATES2 = {0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160};

    /** Where every audio frame of a file starts. */
    static final class Frames {
        final File file;
        private int[] starts = new int[4096];
        private int count;
        double seconds;                         // of one frame

        Frames(File file) throws IOException {
            this.file = file;
            byte[] data = new byte[(int) file.length()];
            try (RandomAccessFile in = new RandomAccessFile(file, "r")) { in.readFully(data); }
            int at = data.length > 10 && data[0] == 'I' && data[1] == 'D' && data[2] == '3'
                    ? 10 + ((data[6] & 127) << 21 | (data[7] & 127) << 14 | (data[8] & 127) << 7 | data[9] & 127) : 0;
            while (at + 4 < data.length) {
                int size = length(data, at);
                // A frame is genuine when another follows it, or when it ends the file.
                if (size == 0 || at + size + 4 < data.length && length(data, at + size) == 0) { at++; continue; }
                if (count > 0 || !header(data, at)) {
                    if (count == starts.length) starts = Arrays.copyOf(starts, count * 2);
                    starts[count++] = at;
                }
                at += size;
            }
            if (count == 0) throw new IOException("Not an MP3");
        }

        private int length(byte[] d, int i) {
            if ((d[i] & 255) != 255 || (d[i + 1] & 0xE6) != 0xE2) return 0;     // layer III
            int version = d[i + 1] >> 3 & 3, rate = d[i + 2] >> 4 & 15, sampling = d[i + 2] >> 2 & 3;
            if (version == 1 || rate == 0 || rate == 15 || sampling == 3) return 0;
            int hertz = new int[]{44100, 48000, 32000}[sampling] >> (version == 3 ? 0 : version == 2 ? 1 : 2);
            int samples = version == 3 ? 1152 : 576;
            seconds = (double) samples / hertz;
            return samples / 8 * 1000 * (version == 3 ? RATES1 : RATES2)[rate] / hertz + (d[i + 2] >> 1 & 1);
        }

        /** The information frame some encoders put first holds no sound. */
        private static boolean header(byte[] d, int i) {
            for (int k = i + 4; k < Math.min(d.length - 4, i + 48); k++) {
                String tag = new String(d, k, 4, java.nio.charset.StandardCharsets.ISO_8859_1);
                if (tag.equals("Xing") || tag.equals("Info") || tag.equals("VBRI")) return true;
            }
            return false;
        }

        int duration() { return (int) (count * seconds * 1000); }

        Mp3 at(int ms) throws IOException {
            // Two frames early: the first ones need sound data from their predecessors.
            int frame = Math.max(0, Math.min(count - 1, (int) (ms / 1000. / seconds) - 2));
            return new Mp3(file, starts[frame], (int) Math.round(frame * seconds * 1000));
        }
    }

    final int start;                            // milliseconds into the recording
    private final RandomAccessFile in;
    private final int offset;

    private Mp3(File file, int offset, int start) throws IOException {
        in = new RandomAccessFile(file, "r");
        this.offset = offset;
        this.start = start;
    }

    @Override public synchronized int readAt(long position, byte[] buffer, int at, int size) throws IOException {
        in.seek(offset + position);
        return size == 0 ? 0 : in.read(buffer, at, size);
    }

    @Override public long getSize() throws IOException { return in.length() - offset; }
    @Override public void close() throws IOException { in.close(); }
}
