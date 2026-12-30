#ifndef HALL_FILTER_H
#define HALL_FILTER_H
#include <stdint.h>
#include <string.h>

/* Mỗi cảm biến có đồng hồ riêng. Chỉ xác nhận sau khoảng ổn định liên tục. */
typedef struct {
    uint8_t candidate[64];
    uint8_t stable[64];
    uint8_t uncertain[64];
    uint32_t changed_at[64];
    uint32_t stable_ms;
} HallFilter;

static inline void HallFilter_Init(HallFilter *f, uint32_t ms) {
    memset(f, 0, sizeof(*f));
    memset(f->candidate, 255, sizeof(f->candidate));
    memset(f->uncertain, 1, sizeof(f->uncertain));
    f->stable_ms = ms;
}

static inline void HallFilter_Sample(HallFilter *f, unsigned i, uint8_t value, uint32_t now, uint8_t valid) {
    if (!valid) {
        f->candidate[i] = 255;
        f->changed_at[i] = now;
        f->uncertain[i] = 1;
        return;
    }
    value = value ? 1 : 0;
    if (f->candidate[i] != value) {
        f->candidate[i] = value;
        f->changed_at[i] = now;
        f->uncertain[i] = 1;
    } else if ((uint32_t)(now - f->changed_at[i]) >= f->stable_ms) {
        f->stable[i] = value;
        f->uncertain[i] = 0;
    }
}
#endif
