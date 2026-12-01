/* The watch's fall model v3, in plain C (float32), for the bench prototype.
 *
 * The network is the one the watch runs through TensorFlow Lite (scripts/training/fall_model_v2.py
 * make_model): Conv1D(16, 7, same) + ReLU, MaxPool(4), Conv1D(32, 5, same) + ReLU, MaxPool(4),
 * Conv1D(32, 3, same) + ReLU, global max, Dense(16) + ReLU, Dense(1) + sigmoid, over a 4 s window at
 * 50 Hz of (x, y, z, |a|) in g, normalised with the training mean and standard deviation.
 *
 * The weights are generated from the shipped .tflite (tools/export_fall_model.py). TensorFlow Lite
 * itself was not ported: its interpreter needs more RAM and flash than this network, and the
 * arithmetic below is checked against it window by window (tests/test_fall_model.c). */
#include "ira_fall_model.h"

#include <math.h>
#include <string.h>

#include "fall_model_weights.h"

#define C1 16
#define C2 32
#define C3 32
#define L1 IRA_MODEL_WINDOW        /* 200 */
#define L2 (L1 / 4)                /* 50 */
#define L3 (L2 / 4)                /* 12 */

/* "same" convolution with ReLU: out[t][o] = relu(b[o] + sum_k sum_i in[t + k - pad][i] * w[o][k][i]) */
static void conv_relu(const float *in, int len, int cin, const float *w, const float *b, int cout, int ks,
                      float *out) {
    const int pad = ks / 2;
    for (int t = 0; t < len; t++) {
        for (int o = 0; o < cout; o++) {
            float acc = b[o];
            for (int k = 0; k < ks; k++) {
                const int src = t + k - pad;
                if (src < 0 || src >= len) continue;
                const float *x = in + src * cin;
                const float *wk = w + (o * ks + k) * cin;
                for (int i = 0; i < cin; i++) acc += x[i] * wk[i];
            }
            out[t * cout + o] = acc > 0.0f ? acc : 0.0f;
        }
    }
}

/* Max pool of 4 with stride 4, "valid": a trailing partial group is dropped, as Keras does. */
static void pool4(const float *in, int len, int ch, float *out) {
    for (int t = 0; t < len / 4; t++)
        for (int c = 0; c < ch; c++) {
            float m = in[(4 * t) * ch + c];
            for (int j = 1; j < 4; j++) {
                const float v = in[(4 * t + j) * ch + c];
                if (v > m) m = v;
            }
            out[t * ch + c] = m;
        }
}

/* Scratch for one inference: 7,168 floats (28 KB), static so the stack stays small on a microcontroller. */
static float s_in[L1 * 4];
static float s_a1[L1 * C1];
static float s_p1[L2 * C1];
static float s_a2[L2 * C2];
static float s_p2[L3 * C2];
static float s_a3[L3 * C3];

float ira_fall_probability(const float window[IRA_FALL_WINDOW][4]) {
    for (int t = 0; t < L1; t++)
        for (int c = 0; c < 4; c++) s_in[t * 4 + c] = (window[t][c] - IRA_MODEL_MEAN[c]) / IRA_MODEL_STD[c];

    conv_relu(s_in, L1, 4, IRA_CONV1_W, IRA_CONV1_B, C1, 7, s_a1);
    pool4(s_a1, L1, C1, s_p1);
    conv_relu(s_p1, L2, C1, IRA_CONV2_W, IRA_CONV2_B, C2, 5, s_a2);
    pool4(s_a2, L2, C2, s_p2);
    conv_relu(s_p2, L3, C2, IRA_CONV3_W, IRA_CONV3_B, C3, 3, s_a3);

    float g[C3];
    for (int c = 0; c < C3; c++) {
        float m = s_a3[c];
        for (int t = 1; t < L3; t++)
            if (s_a3[t * C3 + c] > m) m = s_a3[t * C3 + c];
        g[c] = m;
    }
    float h[16];
    for (int o = 0; o < 16; o++) {
        float acc = IRA_DENSE1_B[o];
        for (int i = 0; i < C3; i++) acc += IRA_DENSE1_W[o * C3 + i] * g[i];
        h[o] = acc > 0.0f ? acc : 0.0f;
    }
    float z = IRA_DENSE2_B[0];
    for (int i = 0; i < 16; i++) z += IRA_DENSE2_W[i] * h[i];
    return 1.0f / (1.0f + expf(-z));
}

float ira_fall_threshold(void) { return IRA_MODEL_THRESHOLD; }
float ira_fall_candidate_g(void) { return IRA_MODEL_CANDIDATE_G; }
const char *ira_fall_model_sha256(void) { return IRA_MODEL_SHA256; }
