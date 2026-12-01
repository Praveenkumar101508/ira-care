/* A tiny test harness: no dependencies, so the tests build anywhere a C compiler does. */
#ifndef IRA_CHECK_H
#define IRA_CHECK_H
#include <stdio.h>
#include <stdlib.h>

static int ira_failures = 0;
static int ira_checks = 0;
#define CHECK(cond) do { ira_checks++; if (!(cond)) { ira_failures++; \
    fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); } } while (0)
#define CHECK_MSG(cond, ...) do { ira_checks++; if (!(cond)) { ira_failures++; \
    fprintf(stderr, "%s:%d: CHECK failed: %s: ", __FILE__, __LINE__, #cond); \
    fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); } } while (0)
#define CHECK_DONE(name) do { printf("%s: %d checks, %d failed\n", name, ira_checks, ira_failures); \
    return ira_failures ? 1 : 0; } while (0)
#endif
