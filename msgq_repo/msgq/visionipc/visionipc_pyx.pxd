# distutils: language = c++
#cython: language_level=3

from .visionipc cimport VisionBuf as cppVisionBuf

# Kept so older callers can still pass a context object. AGNOS 20 has no OpenCL,
# and the client ignores it.
cdef class CLContext:
  pass

cdef class VisionBuf:
  cdef cppVisionBuf * buf
  cdef object _owner

  @staticmethod
  cdef create(cppVisionBuf*, object)
