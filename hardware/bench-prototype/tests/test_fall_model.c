/* The C port of the fall model against TensorFlow Lite, window by window (reference_vectors.h). */
#include <math.h>
#include <string.h>

#include "check.h"
#include "ira_fall_model.h"
#include "reference_vectors.h"
#include "synthetic_windows.h"

/* The largest difference allowed from TensorFlow Lite's probability. TensorFlow Lite runs the int8
 * convolutions as hybrid kernels (it quantises the activations too); the C port keeps them in
 * float32, so the two differ by a little. The float64 reference shows how much (see the header). */
#define TOLERANCE 0.001f

int main(void) {
    static float w[200][4];
    float worst = 0.0f, worst64 = 0.0f;
    int agree = 0;
    for (int k = 0; k < IRA_REF_WINDOWS; k++) {
        ira_synthetic_window(k, w);
        const float p = ira_fall_probability((const float (*)[4])w);
        const float d = fabsf(p - IRA_REF_TFLITE[k]);
        const float d64 = fabsf(p - IRA_REF_FLOAT64[k]);
        if (d > worst) worst = d;
        if (d64 > worst64) worst64 = d64;
        CHECK_MSG(d <= TOLERANCE, "window %d: C %.6f, TensorFlow Lite %.6f", k, p, IRA_REF_TFLITE[k]);
        const int c_says = p >= ira_fall_threshold(), tfl_says = IRA_REF_TFLITE[k] >= ira_fall_threshold();
        CHECK_MSG(c_says == tfl_says, "window %d: decision differs at threshold %.2f", k, ira_fall_threshold());
        agree += c_says == tfl_says;
    }
    printf("fall model: largest gap to TensorFlow Lite %.6f, to float64 %.6f; decisions agree %d of %d\n",
           worst, worst64, agree, IRA_REF_WINDOWS);
    CHECK(fabsf(ira_fall_threshold() - 0.9f) < 1e-6f);
    CHECK(fabsf(ira_fall_candidate_g() - 1.6f) < 1e-6f);
    CHECK(strcmp(ira_fall_model_sha256(), "2cab7c9bcbf60de51d7c42f5690ad549bcbf4f13eb6266c35bf5d0a59b063278") == 0);
    CHECK_DONE("test_fall_model");
}
