// Illustrative example written for this prototype (not from the FlakeFlagger dataset).
public class CacheRegistryTest {
    @Test
    public void registersNewCache() {
        CacheRegistry.getInstance().register("users", new LruCache(100));
        assertEquals(1, CacheRegistry.getInstance().size());
    }

    @Test
    public void startsEmpty() {
        assertEquals(0, CacheRegistry.getInstance().size()); // singleton shared across tests
    }
}
