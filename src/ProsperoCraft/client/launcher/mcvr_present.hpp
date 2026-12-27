// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>

namespace mcvr_present {
// Publish the saved Vulkan present mode for the Mesa VideoOut swapchain. The
// swapchain reads MCVR_PRESENT_MODE in create_swapchain, so this has to run
// before the JVM and the game window start. Auto leaves the environment alone.
inline const char *begin(const char *saved) noexcept {
    int fd = ::open(saved, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return nullptr;
    struct stat info{};
    char choice[16]{};
    bool valid = ::fstat(fd, &info) == 0 && S_ISREG(info.st_mode) &&
                 info.st_size > 0 && info.st_size < (off_t)sizeof(choice);
    ssize_t got = valid ? ::read(fd, choice, sizeof(choice) - 1) : -1;
    ::close(fd);
    if (!valid || got != info.st_size) return nullptr;
    size_t length = static_cast<size_t>(got);
    while (length > 0 && (choice[length - 1] == '\n' || choice[length - 1] == '\r' ||
                          choice[length - 1] == ' ' || choice[length - 1] == '\t'))
        choice[--length] = '\0';
    const char *value = nullptr;
    if (length == 9 && !std::memcmp(choice, "immediate", 9)) value = "immediate";
    else if (length == 7 && !std::memcmp(choice, "mailbox", 7)) value = "mailbox";
    else if (length == 4 && !std::memcmp(choice, "fifo", 4)) value = "fifo";
    if (value == nullptr) return nullptr;
    if (::setenv("MCVR_PRESENT_MODE", value, 1) != 0) return nullptr;
    return value;
}
}
