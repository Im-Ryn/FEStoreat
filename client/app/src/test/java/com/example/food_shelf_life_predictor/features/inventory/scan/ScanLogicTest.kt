package com.example.food_shelf_life_predictor.features.inventory.scan

import com.example.food_shelf_life_predictor.features.inventory.StorageLocation
import com.example.food_shelf_life_predictor.features.inventory.data.ApiException
import com.example.food_shelf_life_predictor.features.inventory.data.PredictionDto
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException

class ScanLogicTest {

    private fun result(conf: Double, fresh: Double, key: String? = "Tomato", manual: Boolean = false) =
        ScanState.Result(
            photoPath = "p",
            prediction = PredictionDto("Tomato", conf, fresh, emptyList()),
            foodKey = key,
            location = StorageLocation.CHILLER,
            manual = manual
        )

    @Test fun spoiled_locksSave_evenWhenConfident() {
        val r = result(conf = 0.95, fresh = 0.18)
        assertTrue(r.spoiled)
        assertFalse(r.canSave)
    }

    @Test fun spoiled_locksSave_evenWhenConfidenceLow() {
        val r = result(conf = 0.45, fresh = 0.18)
        assertTrue(r.spoiled)
        assertFalse(r.canSave)
    }

    @Test fun lowConfidence_needsPickBeforeSave() {
        val noPick = result(conf = 0.42, fresh = 0.85, key = null)
        assertTrue(noPick.unsure)
        assertFalse(noPick.spoiled)
        assertFalse(noPick.canSave)
        assertTrue(noPick.copy(foodKey = "Apple").canSave)
    }

    @Test fun confidentAndFresh_canSave() {
        val r = result(conf = 0.92, fresh = 0.85)
        assertFalse(r.unsure)
        assertTrue(r.canSave)
    }

    @Test fun manualPrediction_hasOnlyOfficialClasses() {
        assertEquals(10, FOOD_CLASSES.size)
        assertNull(foodClassFor("Pizza"))
        assertTrue(manualPrediction("Beef").storageRecommendations.none { it.storageLocation == "room" })
    }

    @Test fun errorMapping() {
        assertEquals(ScanErrorKind.FILE_INVALID, ApiException(413, "x").toScanError().kind)
        assertEquals(ScanErrorKind.FILE_INVALID, ApiException(415, "x").toScanError().kind)
        assertEquals(ScanErrorKind.UNREACHABLE, ApiException(502, "x").toScanError().kind)
        assertEquals(ScanErrorKind.UNREACHABLE, ApiException(503, "x").toScanError().kind)
        assertEquals(ScanErrorKind.TIMEOUT, ApiException(504, "x").toScanError().kind)
        assertEquals(ScanErrorKind.UNREACHABLE, ConnectException().toScanError().kind)
        assertEquals(ScanErrorKind.UNREACHABLE, IOException().toScanError().kind)
        assertEquals(ScanErrorKind.TIMEOUT, SocketTimeoutException().toScanError().kind)
    }

    @Test fun validationError_usesServerMessage() {
        val e = ApiException(422, "fallback", serverMessage = "File bukan gambar")
        val s = e.toScanError()
        assertEquals(ScanErrorKind.VALIDATION, s.kind)
        assertEquals("File bukan gambar", s.serverMessage)
    }
}
