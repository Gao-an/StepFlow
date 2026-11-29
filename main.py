"""StepFlow application entry point."""

from app import create_demo_app


def main() -> None:
    create_demo_app().run()


if __name__ == "__main__":
    main()

