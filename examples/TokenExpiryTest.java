// Illustrative example written for this prototype (not from the FlakeFlagger dataset).
@Test
public void tokenIsValidForOneHour() {
    Token token = tokenService.issue("user-1");
    long expectedExpiry = System.currentTimeMillis() + 3_600_000;
    assertEquals(expectedExpiry, token.getExpiresAt()); // millisecond comparison
}
