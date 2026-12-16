cmake_minimum_required(VERSION 3.5)
if(POLICY CMP0135)
  cmake_policy(SET CMP0135 NEW)
endif()
project(sciunit2-deps NONE)

include(ExternalProject)

set_directory_properties(PROPERTIES EP_BASE build)
set(_LIBEXEC_DIR ${CMAKE_BINARY_DIR}/sciunit2/libexec)
file(MAKE_DIRECTORY "${_LIBEXEC_DIR}")

# A patch change must start from a clean copy of the pinned archive.
set(PTU_PATCH "${CMAKE_CURRENT_SOURCE_DIR}/native/ptu.patch")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${PTU_PATCH}")
file(SHA256 "${PTU_PATCH}" PTU_PATCH_HASH)
ExternalProject_Add(
  ptu
  PREFIX "${CMAKE_BINARY_DIR}/ptu-${PTU_PATCH_HASH}"
  PATCH_COMMAND patch --batch --forward -p1 -i "${PTU_PATCH}"
  # https://github.com/radiant-systems-lab/provenance-to-use at c67135b6ffd8041e7766f474eb692ce44deaa762
  URL "${CMAKE_CURRENT_SOURCE_DIR}/native/ptu.tar.gz"
  URL_HASH SHA256=beb35f3381723f763680f652aabad0f376a8b2db950d90e639f80f627ab898f0
  CMAKE_ARGS -DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE} -DBUILD_TESTING=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5
  INSTALL_COMMAND install -s <BINARY_DIR>/ptu ${_LIBEXEC_DIR}
)

ExternalProject_Add(
  scripter
  # https://github.com/radiant-systems-lab/scripter at fca94548e48eb9ef05ecfaa42d3381085633edc6
  URL "${CMAKE_CURRENT_SOURCE_DIR}/native/scripter.tar.gz"
  URL_HASH SHA256=005e73e14ec663a8cd7b26295bb1a9997caa6bf56a72122ab8827444cd83ecd0
  CMAKE_ARGS -DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE} -DCMAKE_POLICY_VERSION_MINIMUM=3.5
  INSTALL_COMMAND install -s <BINARY_DIR>/scripter ${_LIBEXEC_DIR}
)

ExternalProject_Add(
  vvpkg
  # https://github.com/radiant-systems-lab/sciunit-dedup at 64f496f598a4dd499c09428324110d5f4c7a1b83
  URL "${CMAKE_CURRENT_SOURCE_DIR}/native/vvpkg.tar.gz"
  URL_HASH SHA256=a1fe40a6f0364ae0ded459fd1b411de897147120a42629dd700724d9bb72cabb
  CMAKE_ARGS -DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE} -DCMAKE_POLICY_VERSION_MINIMUM=3.5
  INSTALL_COMMAND install -s <BINARY_DIR>/demo/vv ${_LIBEXEC_DIR}
)
