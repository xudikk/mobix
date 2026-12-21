# Mobix's bridge to CPython (the official Android build from python.org).
# `mobix build apk` puts libpython3.x.so in jniLibs/<abi>/ and the headers in python/<abi>/include/.
cmake_minimum_required(VERSION 3.22)
project(mobixpy C)

set(PY_ROOT ${CMAKE_SOURCE_DIR}/../python/${ANDROID_ABI})
file(GLOB PY_INCLUDE ${PY_ROOT}/include/python3.*)
file(GLOB PY_LIB ${CMAKE_SOURCE_DIR}/../jniLibs/${ANDROID_ABI}/libpython3.*.so)

if(PY_INCLUDE AND PY_LIB)
  add_library(mobixpy SHARED mobixpy.c)
  target_include_directories(mobixpy PRIVATE ${PY_INCLUDE})
  target_link_libraries(mobixpy ${PY_LIB} log)
else()
  # No Python staged (a client-only build): an empty bridge, the app connects to a computer instead.
  add_library(mobixpy SHARED empty.c)
endif()
