// SPDX-License-Identifier: GPL-3.0-or-later
import java.io.IOException;
import java.nio.file.*;
import java.util.List;
import java.util.Locale;

/** Saved Vulkan present mode for the flat-screen VideoOut swapchain (mcvr-present.cfg). */
final class ProsperoPresent {
    static final List<String> VALUES = List.of("auto", "immediate", "mailbox", "fifo");
    static final List<String> LABELS = List.of("Auto  (game default)", "Immediate", "Mailbox", "FIFO");
    static final List<String> DETAILS = List.of(
        "Game default. Usually FIFO, capped at refresh.",
        "Uncapped, may tear. Lowest input delay.",
        "Uncapped, latest frame each refresh.",
        "Synced to display. Capped at refresh rate.");
    private final Path saved;
    private final int active;
    int selected;
    private String warning = "";

    ProsperoPresent(Path root) {
        saved = root.resolve("mcvr-present.cfg");
        String applied = System.getenv("MCVR_PRESENT_MODE");
        int index = applied == null ? -1 : VALUES.indexOf(applied.trim().toLowerCase(Locale.ROOT));
        active = index < 0 ? 0 : index;
        try {
            if (Files.exists(saved)) {
                selected = VALUES.indexOf(Files.readString(saved).trim().toLowerCase(Locale.ROOT));
                if (selected < 0) {
                    selected = 0;
                    warning = "Saved present mode invalid. Using Auto.";
                }
            }
        } catch (IOException failure) {
            selected = 0;
            warning = "Could not read present mode. Using Auto.";
        }
    }

    void save(int choice) throws IOException {
        if (choice < 0 || choice >= VALUES.size()) throw new IOException("Unknown present mode");
        try {
            Path tmp = Files.createTempFile(saved.getParent(), ".mcvr-present-", ".tmp");
            try {
                Files.writeString(tmp, VALUES.get(choice), StandardOpenOption.TRUNCATE_EXISTING);
                Files.move(tmp, saved, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } finally { Files.deleteIfExists(tmp); }
        } catch (IOException failure) {
            warning = "Present mode change failed. Check storage.";
            throw new IOException(warning, failure);
        }
        selected = choice;
        warning = "";
    }

    String label() { return LABELS.get(selected); }

    String detail() {
        if (!warning.isEmpty()) return warning;
        return (active == selected ? "" : "Restart MCVR to apply. ") + DETAILS.get(selected);
    }
}
