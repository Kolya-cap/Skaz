from multiprocessing import freeze_support

if __name__ == "__main__":
    # Libraries start helper processes with sys.executable, which in Skaz.app
    # is Skaz itself. Without this line, before anything else, a download
    # starts Skaz over and over.
    freeze_support()

    from skaz.app import main

    main()
