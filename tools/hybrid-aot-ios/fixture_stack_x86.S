// Original fixed stack/call workload, no external calls or arbitrary addresses.
.intel_syntax noprefix
.text
.globl fixture_stack_x86
fixture_stack_x86:
    sub rsp, 24
    mov [rsp], edi
    mov [rsp+4], esi
    mov eax, edi
    xor eax, esi
    mov [rsp+8], eax
    mov edi, [rsp+8]
    mov esi, [rsp+4]
    call .Lmix
    add eax, [rsp]
    xor eax, [rsp+4]
    add rsp, 24
    ret
.Lmix:
    mov eax, edi
    imul eax, eax, 9
    add eax, esi
    rol eax, 7
    ret
#ifdef __ELF__
.section .note.GNU-stack,"",@progbits
#endif
