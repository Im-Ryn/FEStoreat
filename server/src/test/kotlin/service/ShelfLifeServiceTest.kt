package service

import com.storeat.model.FoodStatus
import com.storeat.service.ShelfLifeService
import java.time.Clock
import java.time.LocalDate
import java.time.ZoneOffset
import kotlin.test.Test
import kotlin.test.assertEquals

class ShelfLifeServiceTest {

    private val fixedClock = Clock.fixed(
        LocalDate.of(2026, 11, 6).atStartOfDay().toInstant(ZoneOffset.UTC),
        ZoneOffset.UTC
    )
    private val service = ShelfLifeService(fixedClock)

    @Test
    fun `expiry date is storage date plus estimated days`() {
        assertEquals(
            LocalDate.of(2026, 11, 11),
            service.calculateExpiryDate(LocalDate.of(2026, 11, 4), 7)
        )
    }

    @Test
    fun `days left counts from today`() {
        assertEquals(5, service.daysLeft(LocalDate.of(2026, 11, 11)))
        assertEquals(-2, service.daysLeft(LocalDate.of(2026, 11, 4)))
    }

    @Test
    fun `status follows the contract thresholds`() {
        assertEquals(FoodStatus.FRESH, service.status(6))
        assertEquals(FoodStatus.EXPIRING_SOON, service.status(5))
        assertEquals(FoodStatus.EXPIRING_SOON, service.status(3))
        assertEquals(FoodStatus.CRITICAL, service.status(2))
        assertEquals(FoodStatus.CRITICAL, service.status(1))
        assertEquals(FoodStatus.EXPIRED, service.status(0))
        assertEquals(FoodStatus.EXPIRED, service.status(-5))
    }
}