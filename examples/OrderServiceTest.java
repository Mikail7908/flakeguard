// Illustrative example written for this prototype (not from the FlakeFlagger dataset).
@Test
public void sendsConfirmationEmailAfterOrder() throws Exception {
    OrderService service = new OrderService(mailer);
    service.placeOrderAsync(new Order("SKU-42", 2));
    Thread.sleep(200); // give the background thread time to send the email
    assertEquals(1, mailer.sentMessages().size());
}
