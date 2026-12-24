package org.parliamo.reader;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.net.Proxy;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.cert.Certificate;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Collections;
import java.util.Locale;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLHandshakeException;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManagerFactory;
import javax.security.auth.x500.X500Principal;

/** HTTPS for the reader's fixed download routes. Never change global WebView or TLS settings. */
final class TeacherConnection {
    private final byte[] certificate;
    private final String pairedOrigin;
    private SSLSocketFactory localTrust;

    TeacherConnection(byte[] certificate) {
        this(certificate, null);
    }

    TeacherConnection(byte[] bundled, Pairing pairing) {
        // A personal APK always uses its bundled certificate, even after an
        // upgrade from a generic app that had another address saved.
        pairedOrigin = bundled == null && pairing != null ? pairing.origin : null;
        certificate = pairedOrigin == null ? bundled : pairing.certificate;
    }

    private static boolean localHost(String host) {
        if (host.length() > 253) return false;
        if (host.equals("localhost") || host.matches("(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+local")) return true;
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) return false;
        for (String part : parts)
            if (!part.matches("0|[1-9][0-9]{0,2}") || Integer.parseInt(part) > 255) return false;
        int a = Integer.parseInt(parts[0]), b = Integer.parseInt(parts[1]);
        return a == 10 || a == 127 || (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168);
    }

    static String origin(String url, boolean allowPassage) {
        if (url == null || url.length() > 16384) return null;
        try {
            URI uri = new URI(url);
            if (!"https".equals(uri.getScheme()) || uri.getRawUserInfo() != null
                    || uri.getPort() == 0 || uri.getPort() > 65535 || uri.getHost() == null
                    || (!uri.getRawPath().isEmpty() && !"/".equals(uri.getRawPath()))
                    || (!allowPassage && (uri.getRawQuery() != null || uri.getRawFragment() != null))) return null;
            String host = uri.getHost().toLowerCase(Locale.ROOT);
            String authority = host + (uri.getPort() < 0 ? "" : ":" + uri.getPort());
            if (!authority.equalsIgnoreCase(uri.getRawAuthority()) || !localHost(host)) return null;
            return "https://" + authority;
        } catch (URISyntaxException invalid) {
            return null;
        }
    }

    private SSLSocketFactory teacherTrust() throws GeneralSecurityException, IOException {
        if (localTrust != null) return localTrust;
        KeyStore anchors = KeyStore.getInstance(KeyStore.getDefaultType());
        anchors.load(null, null);
        if (certificate != null) {
            CertificateFactory factory = CertificateFactory.getInstance("X.509");
            X509Certificate ca = (X509Certificate) factory.generateCertificate(new ByteArrayInputStream(certificate));
            ca.checkValidity();
            if (ca.getBasicConstraints() < 0) throw new GeneralSecurityException("Expected a teacher CA");
            anchors.setCertificateEntry("teacher", ca);
        } else {
            // A generic build can use a teacher CA explicitly installed in Android.
            KeyStore android = KeyStore.getInstance("AndroidCAStore");
            android.load(null, null);
            X500Principal name = new X500Principal("CN=Gem Teacher Local CA");
            for (String alias : Collections.list(android.aliases())) {
                if (!alias.startsWith("user:")) continue;
                Certificate entry = android.getCertificate(alias);
                if (!(entry instanceof X509Certificate)) continue;
                X509Certificate ca = (X509Certificate) entry;
                if (!name.equals(ca.getSubjectX500Principal()) || ca.getBasicConstraints() < 0) continue;
                try {
                    ca.checkValidity();
                } catch (java.security.cert.CertificateException invalid) {
                    continue;
                }
                anchors.setCertificateEntry(alias, ca);
            }
            if (anchors.size() == 0) return null;
        }
        TrustManagerFactory trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        trust.init(anchors);
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(null, trust.getTrustManagers(), null);
        localTrust = context.getSocketFactory();
        return localTrust;
    }

    HttpsURLConnection get(String origin, String path) throws IOException {
        if (origin == null || !origin.equals(origin(origin, false))
                || !path.matches("(?:(?:data|tracks)/[a-z0-9-]+\\.json|audio/[a-z0-9-]+\\.mp3)"))
            throw new IOException("Unknown teacher endpoint");
        URL url = new URL(origin + "/reader/" + path);
        if (pairedOrigin != null && !origin.equals(pairedOrigin)) return open(url, null);
        SSLSocketFactory local = null;
        try {
            local = teacherTrust();
        } catch (GeneralSecurityException | IOException unavailable) {
            if (certificate != null) throw new IOException("Invalid teacher CA", unavailable);
        }
        if (local != null) {
            try {
                return open(url, local);
            } catch (SSLHandshakeException untrusted) {
                if (certificate != null) throw untrusted;
                // A publicly trusted certificate can still pass Android's standard validation.
            }
        }
        return open(url, null);
    }

    private static HttpsURLConnection open(URL url, SSLSocketFactory trust) throws IOException {
        HttpsURLConnection connection = (HttpsURLConnection) url.openConnection(Proxy.NO_PROXY);
        try {
            if (trust != null) connection.setSSLSocketFactory(trust);
            // Leave Android's default HTTPS hostname verifier in place for both trust stores.
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setConnectTimeout(6000);
            connection.setReadTimeout(30000);
            connection.setRequestProperty("Accept-Encoding", "identity");
            if (connection.getResponseCode() != 200) throw new IOException("Transfer unavailable");
            return connection;
        } catch (IOException | RuntimeException error) {
            connection.disconnect();
            throw error;
        }
    }
}
