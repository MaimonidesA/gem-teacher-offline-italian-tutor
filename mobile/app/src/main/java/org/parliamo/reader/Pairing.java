package org.parliamo.reader;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.net.URI;
import java.net.URLDecoder;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.interfaces.RSAPublicKey;
import java.util.Arrays;
import java.util.Base64;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.security.auth.x500.X500Principal;

/** Untrusted link from a local setup page. Never fetch anything before confirmation. */
final class Pairing {
    private static final Pattern LINK = Pattern.compile(
            "parliamo://pair\\?host=([A-Za-z0-9%.]{1,128})&ca=([A-Za-z0-9_-]{1,8192})");
    private static final X500Principal TEACHER = new X500Principal("CN=Gem Teacher Local CA");
    final String origin;
    final byte[] certificate;
    final String code;

    private Pairing(String origin, byte[] certificate) throws GeneralSecurityException {
        this.origin = origin;
        this.certificate = certificate;
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(certificate);
        code = String.format(Locale.ROOT, "%02X%02X-%02X%02X-%02X%02X",
                digest[0], digest[1], digest[2], digest[3], digest[4], digest[5]);
    }

    static Pairing parse(String link) {
        if (link == null || link.length() > 8400) return null;
        Matcher match = LINK.matcher(link);
        if (!match.matches()) return null;
        try {
            String address = URLDecoder.decode(match.group(1), "UTF-8");
            String origin = TeacherConnection.origin(address, false);
            if (!address.equals(origin)) return null;
            // TeacherConnection already checks numeric octets and private ranges.
            String host = URI.create(origin).getHost();
            if (!host.matches("[0-9.]+") || host.startsWith("127.")) return null;
            byte[] der = Base64.getUrlDecoder().decode(match.group(2));
            X509Certificate ca = (X509Certificate) CertificateFactory.getInstance("X.509")
                    .generateCertificate(new ByteArrayInputStream(der));
            boolean[] usage = ca.getKeyUsage();
            if (!Arrays.equals(ca.getEncoded(), der) || !TEACHER.equals(ca.getSubjectX500Principal())
                    || !TEACHER.equals(ca.getIssuerX500Principal()) || ca.getBasicConstraints() != 0
                    || usage == null || usage.length < 6 || !usage[5]
                    || !(ca.getPublicKey() instanceof RSAPublicKey)) return null;
            RSAPublicKey key = (RSAPublicKey) ca.getPublicKey();
            if (key.getModulus().bitLength() < 2048 || key.getModulus().bitLength() > 4096
                    || key.getPublicExponent().bitLength() > 32) return null;
            ca.checkValidity();
            ca.verify(key);
            return new Pairing(origin, der);
        } catch (GeneralSecurityException | IOException | RuntimeException invalid) {
            return null;
        }
    }
}
