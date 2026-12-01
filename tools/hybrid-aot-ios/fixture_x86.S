// Original fixed x86-64 arithmetic routine, SysV argument registers.
.intel_syntax noprefix
.text
.globl fixture_x86
fixture_x86:
    mov eax, edi
    mov ecx, esi
    and ecx, 7
    add ecx, 1
    mov edx, esi
.Lloop:
    imul eax, eax, 13
    add eax, edx
    rol eax, 5
    test eax, 1
    jz .Leven
    xor eax, edx
    jmp .Lnext
.Leven:
    add eax, ecx
.Lnext:
    add edx, 3
    sub ecx, 1
    jnz .Lloop
    ret
#ifdef __ELF__
.section .note.GNU-stack,"",@progbits
#endif
