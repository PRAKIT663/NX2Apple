// Original x86-32 cdecl routine. Three pointers to fixed 32-byte blocks.
.intel_syntax noprefix
.text
.globl fixture_sse2_x86
fixture_sse2_x86:
    mov eax, [esp+4]
    mov edx, [esp+8]
    mov ecx, [esp+12]
    movdqu xmm0, [eax]
    movdqu xmm1, [edx]
    paddd xmm0, xmm1
    pshufd xmm0, xmm0, 0x39
    pxor xmm0, xmm1
    movdqu [ecx], xmm0
    movupd xmm2, [eax+16]
    movupd xmm3, [edx+16]
    mulpd xmm2, xmm3
    addpd xmm2, xmm3
    movupd [ecx+16], xmm2
    ret
.section .note.GNU-stack,"",@progbits
