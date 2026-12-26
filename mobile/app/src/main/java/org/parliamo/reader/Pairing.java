package org.parliamo.reader;

import android.net.http.SslError;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.net.URI;
import java.net.URLDecoder;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManagerFactory;
import javax.security.auth.x500.X500Principal;

/**
 * The optional teacher computer on the home network. Its link is untrusted until the reader has
 * compared the code, and its certificate is trusted for its own address only.
 */
final class Pairing {
    private static final Pattern LINK = Pattern.compile(
            "parliamo://pair\\?host=([A-Za-z0-9%.]{1,128})&ca=([A-Za-z0-9_-]{1,8192})");
    private static final Pattern HOME = Pattern.compile(
            "https://(?:192\\.168|10\\.\\d{1,3}|172\\.(?:1[6-9]|2\\d|3[01]))\\.\\d{1,3}\\.\\d{1,3}(?::\\d{1,5})?");
    private static final X500Principal TEACHER = new X500Principal("CN=Gem Teacher Local CA");
    final String origin, code;
    private final X509Certificate certificate;
    private SSLSocketFactory trust;

    private Pairing(String origin, X509Certificate certificate, byte[] der) throws GeneralSecurityException {
        this.origin = origin;
        this.certificate = certificate;
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(der);
        code = String.format(Locale.ROOT, "%02X%02X-%02X%02X-%02X%02X",
                digest[0], digest[1], digest[2], digest[3], digest[4], digest[5]);
    }

    static Pairing parse(String link) {
        Matcher match = LINK.matcher(link == null || link.length() > 8400 ? "" : link);
        if (!match.matches()) return null;
        try {
            String origin = URLDecoder.decode(match.group(1), "UTF-8");
            if (!HOME.matcher(origin).matches()) return null;
            for (String part : URI.create(origin).getHost().split("\\.")) if (Integer.parseInt(part) > 255) return null;
            byte[] der = Base64.getUrlDecoder().decode(match.group(2));
            X509Certificate ca = (X509Certificate) CertificateFactory.getInstance("X.509")
                    .generateCertificate(new ByteArrayInputStream(der));
            if (!Arrays.equals(ca.getEncoded(), der) || !TEACHER.equals(ca.getSubjectX500Principal())
                    || ca.getBasicConstraints() < 0) return null;
            ca.checkValidity();
            ca.verify(ca.getPublicKey());
            return new Pairing(origin, ca, der);
        } catch (GeneralSecurityException | IOException | RuntimeException invalid) {
            return null;
        }
    }

    /** Whether a page came from this computer: with a certificate that it signed for its own address. */
    boolean signed(SslError error) {
        try {
            X509Certificate shown = error.getCertificate().getX509Certificate();
            shown.checkValidity();
            shown.verify(certificate.getPublicKey());
            for (List<?> name : shown.getSubjectAlternativeNames())
                if (URI.create(origin).getHost().equals(name.get(1))) return error.getUrl().startsWith(origin + "/");
        } catch (GeneralSecurityException | RuntimeException wrong) {
            // Not this computer.
        }
        return false;
    }

    synchronized SSLSocketFactory trust() throws GeneralSecurityException, IOException {
        if (trust == null) {
            KeyStore anchors = KeyStore.getInstance(KeyStore.getDefaultType());
            anchors.load(null, null);
            anchors.setCertificateEntry("teacher", certificate);
            TrustManagerFactory managers = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
            managers.init(anchors);
            SSLContext context = SSLContext.getInstance("TLS");
            context.init(null, managers.getTrustManagers(), null);
            trust = context.getSocketFactory();
        }
        return trust;
    }
}
