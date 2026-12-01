#ifndef IRA_FALL_MODEL_H
#define IRA_FALL_MODEL_H

#ifdef __cplusplus
extern "C" {
#endif

/* The model's window: 200 samples (4 s at 50 Hz) of x, y, z and the magnitude, all in g. */
#define IRA_FALL_WINDOW 200
#define IRA_FALL_RATE_HZ 50

/* The probability that the window is a fall. The window is raw (in g); normalisation is done here.
 * Not reentrant: one inference at a time (static scratch, 28 KB). */
float ira_fall_probability(const float window[IRA_FALL_WINDOW][4]);

/* The shipped decision threshold (0.9) and candidate impact (1.6 g, D-115), from fall_model.json. */
float ira_fall_threshold(void);
float ira_fall_candidate_g(void);

/* The SHA-256 of the reviewed .tflite these weights came from. */
const char *ira_fall_model_sha256(void);

#ifdef __cplusplus
}
#endif
#endif
