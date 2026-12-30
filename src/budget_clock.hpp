#pragma once
#include <ctime>
#ifdef _WIN32
#include <chrono>
#endif

namespace ipg {
inline double budget_seconds() {
#ifdef _WIN32
    // Windows clock() has millisecond resolution and measures elapsed time.
    using Timer = std::chrono::steady_clock;
    static const auto origin = Timer::now();
    return std::chrono::duration<double>(Timer::now() - origin).count();
#else
    return double(std::clock()) / CLOCKS_PER_SEC;
#endif
}
}
