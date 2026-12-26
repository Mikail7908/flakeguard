// SECURITY TEST FIXTURE. Every credential, address and key below is FAKE, written for this
// repository to test redaction (src/redact.py). None of them grant access to anything.
public class LeakyConfigTest {
    private static final String DB_URL = "jdbc:postgresql://svc_flaky:Hunter2-NotReal@10.20.30.40:5432/orders";
    private static final String AWS_ACCESS_KEY_ID = "AKIAFAKEKEY0000TEST1";
    private static final String apiToken = "fg_live_9fQ2xK7mVb4Lp8Zr3Tw6Nc1Hd5Js0Ye";
    private static final String ONCALL_EMAIL = "dev.lead@example.com";
    private static final String SIGNING_KEY = """
        -----BEGIN RSA PRIVATE KEY-----
        MIIEowIBAAKCAQEAfakefakefakefakefakefakefakefakefakefakefakefake
        ZmFrZS1rZXktbWF0ZXJpYWwtZm9yLXJlZGFjdGlvbi10ZXN0cy1vbmx5
        -----END RSA PRIVATE KEY-----
        """;

    @Test
    public void loadsOrdersFromSharedDatabase() throws Exception {
        String password = "Sup3rS3cretFake!";
        Connection conn = DriverManager.getConnection(DB_URL);
        HttpClient http = HttpClient.newHttpClient();
        HttpRequest req = HttpRequest.newBuilder(URI.create("http://10.20.30.41:8080/health"))
            .header("Authorization", "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJmYWtlLXVzZXIifQ.ZmFrZS1zaWduYXR1cmU")
            .build();
        assertEquals(200, http.send(req, BodyHandlers.ofString()).statusCode());
        assertEquals(3, new OrderRepository(conn).countFor(ONCALL_EMAIL)); // rows shared by every CI run
    }
}
