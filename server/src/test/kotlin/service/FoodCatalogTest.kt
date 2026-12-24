package service

import com.storeat.model.FoodCatalog
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class FoodCatalogTest {

    @Test
    fun `matches ignoring case and spaces`(){
        assertEquals("Tomato", FoodCatalog.canonical("   tOmAtO "))
    }

    @Test
    fun `rejects food that arent in 10 class`(){
        assertNull(FoodCatalog.canonical("Egg"))
    }

}
