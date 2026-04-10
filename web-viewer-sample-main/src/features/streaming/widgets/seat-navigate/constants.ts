/** Stadium section codes in the CU seat finder (single-letter, A–Z). */
export const CU_STADIUM_SECTION_LETTERS: readonly string[] = Array.from({ length: 26 }, (_, i) =>
    String.fromCharCode(65 + i),
);
