import multiprocessing

from cratefreak.app import main

if __name__ == "__main__":
    # the scan reads files in separate processes: in the packaged app they start this same
    # program, and freeze_support() makes them run the scan instead of a second window
    multiprocessing.freeze_support()
    main()
