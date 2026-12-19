// Illustrative example written for this prototype (not from the FlakeFlagger dataset).
@Test
public void fetchesLiveGbpToEurRate() throws IOException {
    ExchangeRateClient client = new ExchangeRateClient("https://api.example-rates.com");
    BigDecimal rate = client.latest("GBP", "EUR");
    assertTrue(rate.compareTo(BigDecimal.ONE) > 0);
}
